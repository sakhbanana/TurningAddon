# -*- coding: utf-8 -*-

# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2020 Daniel Wood <s.d.wood.82@googlemail.com>            *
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
import FreeCADGui
from PySide import QtCore, QtGui

# import all turning operations
from PathTurnScripts import PathTurnFaceGui  # noqa: F401
from PathTurnScripts import PathTurnPartoffGui  # noqa: F401
from PathTurnScripts import PathTurnProfileGui  # noqa: F401
from PathTurnScripts import PathTurnRoughGui  # noqa: F401
from PathTurnScripts import PathTurnThreadGui  # noqa: F401
from PathTurnScripts import PathTurnToolHelperGui  # noqa: F401
import os
import re

__dir__ = os.path.dirname(__file__)
iconPath = os.path.join(__dir__, 'Gui/Resources/Icons')


def getIcon(iconName):
    return os.path.join(iconPath, iconName)


def _buildMenu(workbench):
    if workbench == 'CAMWorkbench':

        print('FreeCAD Turning Addon loaded:', workbench)

        mw = FreeCADGui.getMainWindow()
        addonMenu = None

        # Find the main path menu
        CAMMenu = mw.findChild(QtGui.QMenu, "&CAM")

        # the menu bar is rebuilt asynchronously when a workbench is
        # activated, so it may not exist yet when the signal arrives
        if CAMMenu is None:
            return False

        # look the menu up by object name: FreeCAD wipes the title when it
        # retranslates the menu bar, so matching on the text is unreliable
        for action in CAMMenu.actions():
            if action.menu() is not None and \
                    action.menu().objectName() == "Turning_Addons":
                addonMenu = action.menu()
                break

        if addonMenu is None:
            # parent the menu to the CAM menu, an unparented QMenu can be
            # garbage collected while it is still on screen
            addonMenu = QtGui.QMenu("Turning Addon", CAMMenu)
            addonMenu.setObjectName("Turning_Addons")
            addonMenu.setIcon(QtGui.QPixmap(getIcon('CAM-TurningAddon.svg')))

            # insert in front of the dressup menu when it is there,
            # otherwise just append to the end of the CAM menu
            dressupMenu = mw.findChild(QtGui.QMenu, "Path Dressup")

            if dressupMenu is not None:
                CAMMenu.insertMenu(dressupMenu.menuAction(), addonMenu)
            else:
                CAMMenu.addMenu(addonMenu)

        # reapply the title, it is lost on every retranslation
        addonMenu.setTitle("Turning Addon")

        # list of commands to add to the menu, add new commands here:
        commands = ['TurnFace', 'TurnRough', 'TurnProfile', 'TurnThread', 'TurnPartoff',
                    'TurnToolHelper']

        # rebuild from scratch, otherwise the entries pile up each time
        # the CAM workbench is activated
        addonMenu.clear()

        for command in commands:
            addonMenu.addAction(createAction(addonMenu, command))

    return True


def createAction(menu, actionName):
    # space the actionName at caps
    text = re.sub(r"(\w)([A-Z])", r"\1 \2", actionName)
    command = "CAM_" + actionName
    icon = "CAM-" + actionName + ".svg"

    action = QtGui.QAction(menu)
    action.setText(text)
    action.setIcon(QtGui.QPixmap(getIcon(icon)))
    action.setStatusTip("CAM " + actionName + " Operation")
    action.triggered.connect(lambda: FreeCADGui.runCommand(command, 0))

    return action


def updateMenu(workbench, attempt=0):
    """Build the addon menu once the CAM menu bar is available."""

    if workbench != 'CAMWorkbench':
        return

    if _buildMenu(workbench):
        return

    if attempt >= 20:
        FreeCAD.Console.PrintWarning(
            'Turning Addon: CAM menu not found, giving up\n')
        return

    QtCore.QTimer.singleShot(100, lambda: updateMenu(workbench, attempt + 1))


FreeCADGui.getMainWindow().workbenchActivated.connect(updateMenu)
