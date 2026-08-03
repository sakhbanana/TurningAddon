# -*- coding: utf-8 -*-

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2026 TurningAddon contributors                          *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************

import FreeCAD
import Path
import Path.Op.Base as PathOp

from PySide import QtCore

__title__ = "Path Turn Threading Operation"
__url__ = "https://github.com/dubstar-04/TurningAddon"
__doc__ = "Class implementation for single point threading operations (G76)."


def translate(context, text, disambig=None):
    return QtCore.QCoreApplication.translate(context, text, disambig)


# ISO metric threads: designation -> (major diameter, pitch)
# Coarse series first, then the common fine pitches.
METRIC_THREADS = [
    ("M3x0.5", 3.0, 0.5),
    ("M4x0.7", 4.0, 0.7),
    ("M5x0.8", 5.0, 0.8),
    ("M6x1", 6.0, 1.0),
    ("M8x1.25", 8.0, 1.25),
    ("M8x1", 8.0, 1.0),
    ("M10x1.5", 10.0, 1.5),
    ("M10x1.25", 10.0, 1.25),
    ("M10x1", 10.0, 1.0),
    ("M12x1.75", 12.0, 1.75),
    ("M12x1.5", 12.0, 1.5),
    ("M12x1.25", 12.0, 1.25),
    ("M14x2", 14.0, 2.0),
    ("M14x1.5", 14.0, 1.5),
    ("M16x2", 16.0, 2.0),
    ("M16x1.5", 16.0, 1.5),
    ("M18x2.5", 18.0, 2.5),
    ("M18x1.5", 18.0, 1.5),
    ("M20x2.5", 20.0, 2.5),
    ("M20x1.5", 20.0, 1.5),
    ("M22x2.5", 22.0, 2.5),
    ("M24x3", 24.0, 3.0),
    ("M24x2", 24.0, 2.0),
    ("M27x3", 27.0, 3.0),
    ("M30x3.5", 30.0, 3.5),
    ("M33x3.5", 33.0, 3.5),
    ("M36x4", 36.0, 4.0),
]

CUSTOM = "Custom"

# ISO 68-1 profile constants, expressed on diameter:
#   external minor diameter d3 = d - 1.226869 * P
#   internal minor diameter D1 = d - 1.082532 * P
EXTERNAL_MINOR_FACTOR = 1.226869
INTERNAL_MINOR_FACTOR = 1.082532

INFEED_MODES = ["Constant Area", "Constant Depth"]

# G76 L word: where the cycle tapers the thread away at full depth
EXIT_MODES = ["Auto", "Into Groove", "Taper In", "Taper Out", "Taper Both"]
EXIT_L = {"Into Groove": 0, "Taper In": 1, "Taper Out": 2, "Taper Both": 3}


def threadSizeNames():
    """threadSizeNames() ... enumeration values for the ThreadSize property."""
    return [t[0] for t in METRIC_THREADS] + [CUSTOM]


def threadByName(name):
    """threadByName(name) ... return (major, pitch) or None for Custom/unknown."""
    for designation, major, pitch in METRIC_THREADS:
        if designation == name:
            return (major, pitch)
    return None


class ObjectTurnThread(PathOp.ObjectOp):
    """Proxy class for single point threading operations."""

    def opFeatures(self, obj):
        """opFeatures(obj) ... threading needs a tool, Z limits and coolant.
        No heights: a lathe cycle must not be followed by a rapid to Z clearance."""
        return PathOp.FeatureTool | PathOp.FeatureDepths | PathOp.FeatureCoolant

    def initOperation(self, obj):
        """initOperation(obj) ... create the threading properties."""

        obj.addProperty(
            "App::PropertyEnumeration",
            "ThreadSize",
            "Thread",
            translate("TurnThread", "Thread designation, or Custom for free entry"),
        )
        obj.ThreadSize = threadSizeNames()

        obj.addProperty(
            "App::PropertyLength",
            "Pitch",
            "Thread",
            translate("TurnThread", "Thread pitch"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "MajorDiameter",
            "Thread",
            translate("TurnThread", "Nominal major diameter of the thread"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "Length",
            "Thread",
            translate("TurnThread", "Length of the thread along Z, from the start depth"),
        )
        obj.addProperty(
            "App::PropertyBool",
            "Internal",
            "Thread",
            translate("TurnThread", "Cut an internal thread instead of an external one"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "CrestAllowance",
            "Thread",
            translate(
                "TurnThread",
                "Diameter the blank is undersize relative to nominal, i.e. crest truncation",
            ),
        )
        obj.addProperty(
            "App::PropertyLength",
            "XClearance",
            "Thread",
            translate("TurnThread", "Diametrical clearance of the drive line from the crest"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "FirstPassDepth",
            "Thread",
            translate("TurnThread", "Depth of the first cut, on diameter (G76 J)"),
        )
        obj.addProperty(
            "App::PropertyEnumeration",
            "InfeedMode",
            "Thread",
            translate("TurnThread", "Constant area keeps the chip load even (G76 R)"),
        )
        obj.InfeedMode = INFEED_MODES

        obj.addProperty(
            "App::PropertyAngle",
            "CompoundAngle",
            "Thread",
            translate("TurnThread", "Angle successive passes are offset along (G76 Q)"),
        )
        obj.addProperty(
            "App::PropertyInteger",
            "SpringPasses",
            "Thread",
            translate("TurnThread", "Number of spring passes at full depth (G76 H)"),
        )
        obj.addProperty(
            "App::PropertyEnumeration",
            "ThreadExit",
            "Thread",
            translate(
                "TurnThread",
                "How the cycle leaves the thread (G76 L). Auto looks for a relief groove",
            ),
        )
        obj.ThreadExit = EXIT_MODES

        obj.addProperty(
            "App::PropertyLength",
            "ChamferLength",
            "Thread",
            translate("TurnThread", "Length of the tapered exit (G76 E). Zero uses the pitch"),
        )
        obj.addProperty(
            "App::PropertySpeed",
            "MaxAxialFeed",
            "Thread",
            translate(
                "TurnThread",
                "Maximum feed the Z axis can hold, from the machine configuration."
                " Zero disables the check",
            ),
        )

        # computed, shown for verification
        obj.addProperty(
            "App::PropertyLength",
            "DriveLineDiameter",
            "Thread Result",
            translate("TurnThread", "Diameter the cycle is started from"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "CrestDiameter",
            "Thread Result",
            translate("TurnThread", "Diameter of the thread crest"),
        )
        obj.addProperty(
            "App::PropertyLength",
            "RootDiameter",
            "Thread Result",
            translate("TurnThread", "Diameter of the thread root"),
        )
        obj.addProperty(
            "App::PropertyFloat",
            "MaxSpindleSpeed",
            "Thread Result",
            translate(
                "TurnThread",
                "Highest spindle speed the Z axis can follow at this pitch, rev/min",
            ),
        )
        for prop in [
            "DriveLineDiameter",
            "CrestDiameter",
            "RootDiameter",
            "MaxSpindleSpeed",
        ]:
            obj.setEditorMode(prop, 1)  # read-only

        obj.ThreadSize = "M12x1.75"
        obj.Pitch = 1.75
        obj.MajorDiameter = 12.0
        obj.Length = 20.0
        obj.Internal = False
        obj.CrestAllowance = 0.15
        obj.XClearance = 1.0
        obj.FirstPassDepth = 0.5
        obj.InfeedMode = "Constant Area"
        obj.CompoundAngle = 29.5
        obj.SpringPasses = 1
        obj.ThreadExit = "Auto"
        obj.ChamferLength = 0.0
        obj.MaxAxialFeed = 0.0

    def opOnChanged(self, obj, prop):
        """opOnChanged(obj, prop) ... keep the derived values in step."""
        if "Restore" in obj.State:
            return
        if prop == "ThreadSize":
            self.applyThreadSize(obj)
        elif prop == "Length":
            self.updateDepths(obj, True)

    def applyThreadSize(self, obj):
        """applyThreadSize(obj) ... fill pitch and major diameter from the table."""
        size = threadByName(obj.ThreadSize)
        if size is None:
            return False
        major, pitch = size
        if obj.MajorDiameter.Value != major:
            obj.MajorDiameter = major
        if obj.Pitch.Value != pitch:
            obj.Pitch = pitch
        return True

    def threadGeometry(self, obj):
        """threadGeometry(obj) ... return (driveLineDia, crestDia, rootDia, I, K).

        Everything is on diameter. LinuxCNC reads I, J and K as diameters when
        G7 is active, and the post processor doubles X only, so these values go
        into the G76 block unchanged.
        """
        pitch = obj.Pitch.Value
        major = obj.MajorDiameter.Value
        allowance = obj.CrestAllowance.Value
        clearance = obj.XClearance.Value

        if obj.Internal:
            # crest of an internal thread sits at the bore, cutting goes outward
            crest = major - INTERNAL_MINOR_FACTOR * pitch
            root = major + allowance
            driveLine = crest - clearance
            i = clearance
        else:
            crest = major - allowance
            root = major - EXTERNAL_MINOR_FACTOR * pitch
            driveLine = crest + clearance
            i = -clearance

        k = abs(root - crest)
        return (driveLine, crest, root, i, k)

    def detectExit(self, obj, root):
        """detectExit(obj, root) ... 'Into Groove' if the part is relieved at the end of
        the thread, 'Taper Out' otherwise.

        A thread that ends against full material has to be tapered away at depth,
        otherwise the tool runs into the shoulder at the bottom of the last pass.
        When a relief groove is already cut the run-out has somewhere to go."""

        if obj.Internal:
            # a relieved bore reads the other way round, not worth guessing
            return "Taper Out"

        zEnd = obj.FinalDepth.Value
        # sample on the end plane and just past it: a groove usually starts exactly
        # where the thread stops, and a section taken on the boundary is ambiguous
        radius = None
        for z in [zEnd, zEnd - 0.1]:
            r = self.outerRadiusAt(z)
            if r is not None:
                radius = r if radius is None else min(radius, r)

        if radius is None:
            return "Taper Out"

        if radius <= root / 2.0 + 0.01:
            return "Into Groove"

        return "Taper Out"

    def outerRadiusAt(self, z):
        """outerRadiusAt(z) ... largest radius of the part at height z, None if unknown."""
        try:
            section = self.model[0].Shape.slice(FreeCAD.Vector(0, 0, 1), z)
        except Exception:  # noqa: BLE001 - detection must never block the operation
            return None

        if not section:
            return None

        radius = 0.0
        for wire in section:
            for vertex in wire.Vertexes:
                radius = max(radius, (vertex.X ** 2 + vertex.Y ** 2) ** 0.5)
        return radius

    def checkSpindleSpeed(self, obj, pitch):
        """checkSpindleSpeed(obj, pitch) ... a threading pass feeds at spindle speed times
        pitch, which is easily above what a small lathe's Z axis can hold.

        MaxAxialFeed comes from the machine configuration (LinuxCNC [AXIS_Z] MAX_VELOCITY)
        and is stored per job in the setup sheet."""

        maxFeed = obj.MaxAxialFeed.Value  # internal units are mm/s
        if maxFeed <= 0:
            obj.MaxSpindleSpeed = 0.0
            return

        maxSpeed = maxFeed * 60.0 / pitch
        obj.MaxSpindleSpeed = round(maxSpeed, 1)

        speed = obj.ToolController.SpindleSpeed
        if speed <= 0:
            return

        if speed > maxSpeed:
            raise RuntimeError(
                translate(
                    "TurnThread",
                    "Spindle speed %.0f rev/min needs %.0f mm/min along Z, the axis holds "
                    "%.0f mm/min. Drop the speed to %.0f rev/min or below.",
                )
                % (speed, speed * pitch, maxFeed * 60.0, maxSpeed)
            )

    def opExecute(self, obj):
        """opExecute(obj) ... emit the positioning move and the G76 cycle."""
        Path.Log.track()

        # drop any earlier result: if this run raises, the operation must not be
        # left holding a stale path that would still reach the post processor
        obj.Path = Path.Path([])

        if not self.applyThreadSize(obj) and obj.ThreadSize != CUSTOM:
            Path.Log.warning(
                translate("TurnThread", "Unknown thread designation, using the entered values")
            )

        pitch = obj.Pitch.Value
        major = obj.MajorDiameter.Value

        if pitch <= 0:
            raise RuntimeError(translate("TurnThread", "Thread pitch must be greater than zero"))

        if major <= 0:
            raise RuntimeError(
                translate("TurnThread", "Major diameter must be greater than zero")
            )

        zStart = obj.StartDepth.Value
        zEnd = obj.FinalDepth.Value

        if zStart <= zEnd:
            raise RuntimeError(
                translate("TurnThread", "Start depth must be greater than final depth")
            )

        driveLine, crest, root, i, k = self.threadGeometry(obj)

        if k <= 0:
            raise RuntimeError(translate("TurnThread", "Computed thread depth is zero"))

        if not obj.Internal and root <= 0:
            raise RuntimeError(
                translate("TurnThread", "Thread root diameter is at or below the centre line")
            )

        obj.DriveLineDiameter = driveLine
        obj.CrestDiameter = crest
        obj.RootDiameter = root

        self.checkSpindleSpeed(obj, pitch)

        infeed = 2.0 if obj.InfeedMode == "Constant Area" else 1.0
        springPasses = max(0, obj.SpringPasses)

        exitMode = obj.ThreadExit
        if exitMode == "Auto":
            exitMode = self.detectExit(obj, root)
        taper = EXIT_L.get(exitMode, 0)
        chamfer = obj.ChamferLength.Value or pitch

        label = "%s thread, %s" % (
            obj.ThreadSize,
            "internal" if obj.Internal else "external",
        )
        self.commandlist.append(Path.Command("(%s)" % label))

        # X is a radius here, the post processor doubles it for G7
        self.commandlist.append(
            Path.Command("G0", {"X": driveLine / 2.0, "Z": zStart})
        )
        params = {
            "P": pitch,
            "Z": zEnd,
            "I": i,
            "J": obj.FirstPassDepth.Value,
            "K": k,
            "R": infeed,
            "Q": obj.CompoundAngle.Value,
            "H": springPasses,
        }

        # E and L are only meaningful together, and L0 is the G76 default
        if taper:
            params["E"] = chamfer
            params["L"] = taper

        self.commandlist.append(Path.Command("G76", params))

    def opSetDefaultValues(self, obj, job):
        """opSetDefaultValues(obj, job) ... start at the stock face, run Length along Z."""
        zMax = job.Stock.Shape.BoundBox.ZMax
        obj.OpStartDepth = zMax
        obj.OpFinalDepth = zMax - obj.Length.Value

    def opUpdateDepths(self, obj):
        """opUpdateDepths(obj) ... the end of the thread follows the start and the length.

        StartDepth is bound to OpStartDepth by the job's setup sheet until the user
        overrides it, so read the effective StartDepth rather than OpStartDepth."""
        obj.OpStartDepth = obj.OpStockZMax
        obj.OpFinalDepth = obj.StartDepth.Value - obj.Length.Value


def SetupProperties():
    return [
        "ThreadSize",
        "Pitch",
        "MajorDiameter",
        "Length",
        "Internal",
        "CrestAllowance",
        "XClearance",
        "FirstPassDepth",
        "InfeedMode",
        "CompoundAngle",
        "SpringPasses",
        "ThreadExit",
        "ChamferLength",
        "MaxAxialFeed",
    ]


def Create(name, obj=None, parentJob=None):
    """Create(name) ... Creates and returns a TurnThread operation."""
    if obj is None:
        obj = FreeCAD.ActiveDocument.addObject("Path::FeaturePython", name)
    obj.Proxy = ObjectTurnThread(obj, name, parentJob)
    return obj
