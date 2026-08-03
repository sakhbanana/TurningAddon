# ***************************************************************************
# *   Copyright (c) 2014 sliptonic <shopinthewoods@gmail.com>                *
# *   Copyright (c) 2026 TurningAddon contributors                          *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Lesser General Public License for more details.                   *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************
"""LinuxCNC post processor for turning (lathe) operations.

Derived from linuxcnc_turn_post.py, with the lathe specifics that the
original left to the user:

  * G18 (ZX plane) in the pre/postamble instead of G17
  * G7 diameter mode: X values coming out of Path are radii and are
    doubled on output (use --radius-mode to keep radii and emit G8)
  * explicit feed mode: G94 mm/min by default, G95 mm/rev with
    --feed-per-rev (needs a spindle encoder on the machine)
  * the Y word is never emitted
  * no F word on rapids
  * LF line endings regardless of host platform
"""

from __future__ import print_function

import argparse
import datetime
import shlex

import FreeCAD
from FreeCAD import Units
import Path
import Path.Post.Utils as PostUtils

try:  # FreeCAD >= 1.0 keeps findParentJob in Path.Base.Util or PathScripts
    from Path.Base import Util as PathUtils
    PathUtils.findParentJob
except (ImportError, AttributeError):  # pragma: no cover
    import PathScripts.PathUtils as PathUtils


TOOLTIP = '''
Postprocessor for LinuxCNC lathes, driven by the TurningAddon operations.

Emits G18 / G7 (diameter) / G94 by default. Import and call directly:

    import linuxcnc_lathe_post
    linuxcnc_lathe_post.export(objectslist, "/path/to/file.ngc", "")
'''

now = datetime.datetime.now()

parser = argparse.ArgumentParser(prog='linuxcnc_lathe', add_help=False)
parser.add_argument('--no-header', action='store_true', help='suppress header output')
parser.add_argument('--no-comments', action='store_true', help='suppress comment output')
parser.add_argument('--line-numbers', action='store_true', help='prefix with line numbers')
parser.add_argument('--no-show-editor', action='store_true',
                    help="don't pop up editor before writing output")
parser.add_argument('--precision', default='3', help='number of digits of precision, default=3')
parser.add_argument('--preamble', help='commands issued before the first operation')
parser.add_argument('--postamble', help='commands issued after the last operation')
parser.add_argument('--inches', action='store_true', help='US imperial mode (G20)')
parser.add_argument('--modal', action='store_true', help='suppress repeated G-commands')
parser.add_argument('--axis-modal', action='store_true', help='suppress repeated axis values')
parser.add_argument('--no-tlo', action='store_true',
                    help='suppress tool length offset (G43) after tool changes')
parser.add_argument('--radius-mode', action='store_true',
                    help='emit X as radius with G8 instead of diameter with G7')
parser.add_argument('--feed-per-rev', action='store_true',
                    help='G95: feed in mm/rev instead of mm/min (requires a spindle encoder)')
parser.add_argument('--percent', action='store_true',
                    help='wrap the program in %% delimiter lines')
parser.add_argument('--m30', action='store_true',
                    help='end the program with M30 (end and rewind) instead of M2')
parser.add_argument('--z-offset', default='0',
                    help='value added to every Z on output, in output units. Use to move '
                         'the program origin, e.g. --z-offset=-60 to put Z0 on the free '
                         'end when the model has it at Z60. Arc centre offsets (I/K) are '
                         'incremental and are left alone.')

TOOLTIP_ARGS = parser.format_help()

# These globals set common customization preferences
OUTPUT_COMMENTS = True
OUTPUT_HEADER = True
OUTPUT_LINE_NUMBERS = False
SHOW_EDITOR = True
MODAL = False           # if true commands are suppressed if the same as previous line
USE_TLO = True          # if true G43 will be output following tool changes
DIAMETER_MODE = True    # if true X is doubled and G7 is emitted, else G8
FEED_PER_REV = False    # if true G95 and F in mm/rev, else G94 and F in mm/min
Z_OFFSET = 0.0          # added to every Z on output, in output units
PERCENT = False         # if true the program is wrapped in % delimiter lines
END_M30 = False         # if true the program ends with M30 instead of M2
OUTPUT_DOUBLES = True   # if false duplicate axis values are suppressed
COMMAND_SPACE = " "
LINENR = 100            # line number starting value

# These globals will be reflected in the Machine configuration of the project
UNITS = "G21"           # G21 for metric, G20 for us standard
UNIT_SPEED_FORMAT = 'mm/min'
UNIT_FORMAT = 'mm'

MACHINE_NAME = "LinuxCNC lathe"
PRECISION = 3

# Filled in by parse() from the M3/M4 lines so G95 can convert mm/min -> mm/rev
CURRENT_RPM = 0.0

# Pre operation text will be inserted before every operation
PRE_OPERATION = ''''''

# Post operation text will be inserted after every operation
POST_OPERATION = ''''''

# Tool Change commands will be inserted before a tool change
TOOL_CHANGE = ''''''

# to distinguish python built-in open function from the one declared below
if open.__module__ in ['__builtin__', 'io']:
    pythonopen = open


def _preamble():
    """Default preamble, built from the current mode flags."""
    return "G18 G54 G40 G49 G80 G90\n%s\n%s\n" % (
        "G7" if DIAMETER_MODE else "G8",
        "G95" if FEED_PER_REV else "G94",
    )


def _postamble():
    return "M05\nG18 G54 G90 G80 G40\n%s\n" % ("M30" if END_M30 else "M2")


PREAMBLE = None    # None => use _preamble(); a string overrides it
POSTAMBLE = None


def processArguments(argstring):
    # pylint: disable=global-statement
    global OUTPUT_HEADER
    global OUTPUT_COMMENTS
    global OUTPUT_LINE_NUMBERS
    global SHOW_EDITOR
    global PRECISION
    global PREAMBLE
    global POSTAMBLE
    global UNITS
    global UNIT_SPEED_FORMAT
    global UNIT_FORMAT
    global MODAL
    global USE_TLO
    global DIAMETER_MODE
    global FEED_PER_REV
    global Z_OFFSET
    global PERCENT
    global END_M30
    global OUTPUT_DOUBLES

    try:
        args = parser.parse_args(shlex.split(argstring))
        if args.no_header:
            OUTPUT_HEADER = False
        if args.no_comments:
            OUTPUT_COMMENTS = False
        if args.line_numbers:
            OUTPUT_LINE_NUMBERS = True
        if args.no_show_editor:
            SHOW_EDITOR = False
        PRECISION = int(args.precision)
        if args.inches:
            UNITS = 'G20'
            UNIT_SPEED_FORMAT = 'in/min'
            UNIT_FORMAT = 'in'
            PRECISION = 4
        if args.modal:
            MODAL = True
        if args.no_tlo:
            USE_TLO = False
        if args.radius_mode:
            DIAMETER_MODE = False
        if args.feed_per_rev:
            FEED_PER_REV = True
        Z_OFFSET = float(args.z_offset)
        if args.percent:
            PERCENT = True
        if args.m30:
            END_M30 = True
        if args.axis_modal:
            OUTPUT_DOUBLES = False
        # the explicit pre/postamble wins over the generated one
        PREAMBLE = args.preamble
        POSTAMBLE = args.postamble
    except Exception:  # pylint: disable=broad-except
        return False

    return True


def export(objectslist, filename, argstring):
    # pylint: disable=global-statement
    global UNITS
    global UNIT_FORMAT
    global UNIT_SPEED_FORMAT
    global CURRENT_RPM
    global LINENR

    if not processArguments(argstring):
        return None

    CURRENT_RPM = 0.0
    LINENR = 100  # restart numbering, otherwise a second export continues it

    for obj in objectslist:
        if not hasattr(obj, "Path"):
            print("the object " + obj.Name +
                  " is not a path. Please select only path and Compounds.")
            return None

    print("postprocessing...")
    gcode = ""

    # the % delimiters sit outside everything else, line numbers included
    if PERCENT:
        gcode += "%\n"

    # write header
    if OUTPUT_HEADER:
        gcode += linenumber() + "(Exported by FreeCAD)\n"
        gcode += linenumber() + "(Post Processor: " + __name__ + ")\n"
        gcode += linenumber() + "(Output Time: " + str(now) + ")\n"

    # write the preamble
    if OUTPUT_COMMENTS:
        gcode += linenumber() + "(begin preamble)\n"
    for line in (PREAMBLE if PREAMBLE is not None else _preamble()).splitlines(False):
        gcode += linenumber() + line + "\n"
    gcode += linenumber() + UNITS + "\n"
    if OUTPUT_COMMENTS and Z_OFFSET:
        gcode += linenumber() + "(Z offset applied: %+.3f %s)\n" % (Z_OFFSET, UNIT_FORMAT)

    for obj in objectslist:

        # skip inactive operations
        if hasattr(obj, 'Active') and not obj.Active:
            continue
        if hasattr(obj, 'Base') and hasattr(obj.Base, 'Active') and not obj.Base.Active:
            continue

        # fetch machine details
        job = PathUtils.findParentJob(obj)
        myMachine = 'not set'

        if hasattr(job, "MachineName"):
            myMachine = job.MachineName

        if hasattr(job, "MachineUnits"):
            if job.MachineUnits == "Metric":
                UNITS = "G21"
                UNIT_FORMAT = 'mm'
                UNIT_SPEED_FORMAT = 'mm/min'
            else:
                UNITS = "G20"
                UNIT_FORMAT = 'in'
                UNIT_SPEED_FORMAT = 'in/min'

        # do the pre_op
        if OUTPUT_COMMENTS:
            gcode += linenumber() + "(begin operation: %s)\n" % obj.Label
            gcode += linenumber() + "(machine: %s, %s)\n" % (myMachine, UNIT_SPEED_FORMAT)
        for line in PRE_OPERATION.splitlines(True):
            gcode += linenumber() + line

        # get coolant mode
        coolantMode = 'None'
        if hasattr(obj, "CoolantMode"):
            coolantMode = obj.CoolantMode
        elif hasattr(obj, 'Base') and hasattr(obj.Base, "CoolantMode"):
            coolantMode = obj.Base.CoolantMode

        if coolantMode != 'None':
            if OUTPUT_COMMENTS:
                gcode += linenumber() + '(Coolant On: ' + coolantMode + ')\n'
            if coolantMode == 'Flood':
                gcode += linenumber() + 'M8\n'
            elif coolantMode == 'Mist':
                gcode += linenumber() + 'M7\n'

        # process the operation gcode
        gcode += parse(obj)

        # do the post_op
        if OUTPUT_COMMENTS:
            gcode += linenumber() + "(finish operation: %s)\n" % obj.Label
        for line in POST_OPERATION.splitlines(True):
            gcode += linenumber() + line

        if coolantMode != 'None':
            if OUTPUT_COMMENTS:
                gcode += linenumber() + '(Coolant Off: ' + coolantMode + ')\n'
            gcode += linenumber() + 'M9\n'

    # do the post_amble
    if OUTPUT_COMMENTS:
        gcode += linenumber() + "(begin postamble)\n"
    for line in (POSTAMBLE if POSTAMBLE is not None else _postamble()).splitlines(True):
        gcode += linenumber() + line

    if PERCENT:
        gcode += "%\n"

    if FreeCAD.GuiUp and SHOW_EDITOR:
        final = gcode
        if len(gcode) > 100000:
            print("Skipping editor since output is greater than 100kb")
        else:
            dia = PostUtils.GCodeEditorDialog()
            dia.editor.setText(gcode)
            if dia.exec_():
                final = dia.editor.toPlainText()
    else:
        final = gcode

    print("done postprocessing.")

    if filename != '-':
        # newline='' keeps the explicit \n above from becoming \r\n on Windows
        with pythonopen(filename, "w", newline='') as gfile:
            gfile.write(final)

    return final


def linenumber():
    # pylint: disable=global-statement
    global LINENR
    if OUTPUT_LINE_NUMBERS is True:
        LINENR += 10
        return "N" + str(LINENR) + " "
    return ""


def parse(pathobj):
    # pylint: disable=global-statement
    global CURRENT_RPM

    out = ""
    lastcommand = None
    precision_string = '.' + str(PRECISION) + 'f'
    currLocation = {}

    # the order of parameters
    params = ['X', 'Y', 'Z', 'A', 'B', 'C', 'I', 'J', 'K', 'E',
              'F', 'S', 'T', 'Q', 'R', 'L', 'H', 'D', 'P']
    firstmove = Path.Command("G0", {"X": -1, "Y": -1, "Z": -1, "F": 0.0})
    currLocation.update(firstmove.Parameters)

    if hasattr(pathobj, "Group"):  # a compound or project
        for p in pathobj.Group:
            out += parse(p)
        return out

    if not hasattr(pathobj, "Path"):  # groups may hold stock and the like
        return out

    for c in pathobj.Path.Commands:

        outstring = []
        command = c.Name
        outstring.append(command)

        if MODAL is True and command == lastcommand:
            outstring.pop(0)

        if c.Name[0] == '(' and not OUTPUT_COMMENTS:  # command is a comment
            continue

        # remember the spindle speed so G95 can convert the feed
        if command in ('M3', 'M03', 'M4', 'M04') and 'S' in c.Parameters:
            CURRENT_RPM = float(c.Parameters['S'])

        for param in params:
            if param not in c.Parameters:
                continue

            if param == 'F':
                if c.Name in ["G0", "G00"]:
                    continue  # rapids take no feed
                speed = Units.Quantity(c.Parameters['F'], FreeCAD.Units.Velocity)
                feed = float(speed.getValueAs(UNIT_SPEED_FORMAT))
                if feed <= 0.0:
                    continue
                if FEED_PER_REV:
                    if CURRENT_RPM <= 0.0:
                        continue  # no spindle speed known yet, cannot convert
                    feed = feed / CURRENT_RPM
                    outstring.append('F' + format(feed, '.4f'))
                else:
                    outstring.append('F' + format(feed, precision_string))

            elif param in ('T', 'H', 'D', 'S', 'L'):
                outstring.append(param + str(int(c.Parameters[param])))

            else:
                if (not OUTPUT_DOUBLES) and (param in currLocation) \
                        and (currLocation[param] == c.Parameters[param]):
                    continue
                if param == 'Y':
                    continue  # a lathe has no Y

                pos = Units.Quantity(c.Parameters[param], FreeCAD.Units.Length)
                value = float(pos.getValueAs(UNIT_FORMAT))
                # LinuxCNC: with G7 the X word is a diameter, but arc centre
                # offsets (I/J/K) stay radii, so only X is doubled here.
                # I/K are incremental from the arc start, so the Z shift must
                # not be applied to them either - only to the Z word itself.
                if param == 'X' and DIAMETER_MODE:
                    value *= 2.0
                elif param == 'Z':
                    value += Z_OFFSET
                outstring.append(param + format(value, precision_string))

        lastcommand = command
        currLocation.update(c.Parameters)

        # check for tool change
        tlo_line = None
        if command == 'M6':
            out += linenumber() + "M5\n"
            for line in TOOL_CHANGE.splitlines(True):
                out += linenumber() + line
            if USE_TLO:
                # emitted on its own line after the tool change, see below
                tlo_line = 'G43 H' + str(int(c.Parameters['T']))

        if command == "message":
            if OUTPUT_COMMENTS is False:
                continue
            outstring.pop(0)  # remove the command

        if len(outstring) >= 1:
            if OUTPUT_LINE_NUMBERS:
                outstring.insert(0, linenumber())
            out += COMMAND_SPACE.join(w for w in outstring if w) + "\n"

        if tlo_line:
            out += linenumber() + tlo_line + "\n"

    return out


print(__name__ + " gcode postprocessor loaded.")
