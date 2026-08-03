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
# ***************************************************************************

import FreeCAD
import FreeCADGui
import Path.Log as PathLog
import Path.Op.Gui.Base as PathOpGui

import PathTurnScripts.PathTurnThread as PathTurnThread
import PathTurnScripts.PathTurnAddonHelpers as PathTurnHelpers

from PySide import QtCore

__title__ = "Path Turn Threading Gui"
__url__ = "https://github.com/dubstar-04/TurningAddon"
__doc__ = "Gui implementation for single point threading operations."

LOGLEVEL = False

if LOGLEVEL:
    PathLog.setLevel(PathLog.Level.DEBUG, PathLog.thisModule())
    PathLog.trackModule(PathLog.thisModule())
else:
    PathLog.setLevel(PathLog.Level.NOTICE, PathLog.thisModule())


class TaskPanelOpPage(PathOpGui.TaskPanelPage):
    """Page controller class for the threading operation."""

    def initPage(self, obj):
        self.updating = False  # pylint: disable=attribute-defined-outside-init

    def getForm(self):
        """getForm() ... return UI"""
        threadUi = PathTurnHelpers.getResourcePath("PageOpTurnThreadEdit.ui")
        return FreeCADGui.PySideUic.loadUi(threadUi)

    def getFields(self, obj):
        """getFields(obj) ... transfer values from the UI to the object."""
        PathLog.track()

        form = self.form.threadForm.currentText()
        if obj.ThreadForm != form:
            obj.ThreadForm = form

        size = self.form.threadSize.currentText()
        if size and size in obj.getEnumerationsOfProperty("ThreadSize"):
            if obj.ThreadSize != size:
                obj.ThreadSize = size

        obj.TaperRatio = self.form.taperRatio.value()

        obj.Pitch = self.form.pitch.value()
        obj.MajorDiameter = self.form.majorDiameter.value()
        obj.Length = self.form.threadLength.value()
        obj.CrestAllowance = self.form.crestAllowance.value()
        obj.XClearance = self.form.xClearance.value()
        obj.FirstPassDepth = self.form.firstPass.value()
        obj.CompoundAngle = self.form.compoundAngle.value()
        obj.SpringPasses = self.form.springPasses.value()

        obj.ChamferLength = self.form.chamferLength.value()
        obj.MaxAxialFeed = "{} mm/min".format(self.form.maxAxialFeed.value())

        mode = self.form.infeedMode.currentText()
        if obj.InfeedMode != mode:
            obj.InfeedMode = mode

        exitMode = self.form.threadExit.currentText()
        if obj.ThreadExit != exitMode:
            obj.ThreadExit = exitMode

        internal = self.form.internalThread.isChecked()
        if obj.Internal != internal:
            obj.Internal = internal

        self.updateToolController(obj, self.form.toolController)
        self.updateCoolant(obj, self.form.coolantController)

    def setFields(self, obj):
        """setFields(obj) ... transfer the object's values to the UI."""
        PathLog.track()

        self.updating = True

        self.form.threadForm.blockSignals(True)
        self.form.threadForm.clear()
        self.form.threadForm.addItems(obj.getEnumerationsOfProperty("ThreadForm"))
        index = self.form.threadForm.findText(obj.ThreadForm)
        if index >= 0:
            self.form.threadForm.setCurrentIndex(index)
        self.form.threadForm.blockSignals(False)

        self.form.threadSize.blockSignals(True)
        self.form.threadSize.clear()
        self.form.threadSize.addItems(obj.getEnumerationsOfProperty("ThreadSize"))
        index = self.form.threadSize.findText(obj.ThreadSize)
        if index >= 0:
            self.form.threadSize.setCurrentIndex(index)
        self.form.threadSize.blockSignals(False)

        self.form.infeedMode.blockSignals(True)
        self.form.infeedMode.clear()
        self.form.infeedMode.addItems(obj.getEnumerationsOfProperty("InfeedMode"))
        index = self.form.infeedMode.findText(obj.InfeedMode)
        if index >= 0:
            self.form.infeedMode.setCurrentIndex(index)
        self.form.infeedMode.blockSignals(False)

        self.form.threadExit.blockSignals(True)
        self.form.threadExit.clear()
        self.form.threadExit.addItems(obj.getEnumerationsOfProperty("ThreadExit"))
        index = self.form.threadExit.findText(obj.ThreadExit)
        if index >= 0:
            self.form.threadExit.setCurrentIndex(index)
        self.form.threadExit.blockSignals(False)

        self.form.pitch.setValue(obj.Pitch.Value)
        self.form.majorDiameter.setValue(obj.MajorDiameter.Value)
        self.form.threadLength.setValue(obj.Length.Value)
        self.form.taperRatio.setValue(obj.TaperRatio)
        self.form.crestAllowance.setValue(obj.CrestAllowance.Value)
        self.form.xClearance.setValue(obj.XClearance.Value)
        self.form.firstPass.setValue(obj.FirstPassDepth.Value)
        self.form.compoundAngle.setValue(obj.CompoundAngle.Value)
        self.form.springPasses.setValue(obj.SpringPasses)
        self.form.chamferLength.setValue(obj.ChamferLength.Value)
        # the property is a velocity, stored in mm/s internally
        self.form.maxAxialFeed.setValue(obj.MaxAxialFeed.Value * 60.0)

        self.form.internalThread.setCheckState(
            QtCore.Qt.Checked if obj.Internal else QtCore.Qt.Unchecked
        )

        self.setupToolController(obj, self.form.toolController)
        self.setupCoolant(obj, self.form.coolantController)

        self.updateTableState(obj)
        self.updateSummary(obj)

        self.updating = False

    def registerSignalHandlers(self, obj):
        """registerSignalHandlers(obj) ... the detect button is an action, not a value."""
        self.form.detectSize.clicked.connect(lambda: self.detectSize(obj))

    def detectSize(self, obj):
        """detectSize(obj) ... measure the model and preselect the nearest size."""
        found = obj.Proxy.detectSizeFromModel(obj)
        if found is None:
            self.form.summary.setText(
                FreeCAD.Qt.translate(
                    "TurnThread", "Nothing measurable in the Z range of this operation"
                )
            )
            return

        designation, measured = found
        index = self.form.threadSize.findText(designation)
        if index >= 0:
            self.form.threadSize.setCurrentIndex(index)
        self.form.summary.setText(
            "measured ⌀%.3f in the model, nearest size %s" % (measured, designation)
        )

    def updateTableState(self, obj):
        """updateTableState(obj) ... pitch and diameter are only free for Custom."""
        custom = obj.ThreadSize == PathTurnThread.CUSTOM
        taper = obj.Proxy.isTaper(obj)
        self.form.pitch.setEnabled(custom)
        self.form.majorDiameter.setEnabled(custom)
        self.form.taperRatio.setEnabled(taper)
        # the table of metric sizes is what the measurement is matched against
        self.form.detectSize.setEnabled(not taper)
        # these are G76 words, a G33 taper has no use for them.
        # the infeed mode still applies: it picks the pass schedule
        for widget in [self.form.compoundAngle, self.form.threadExit,
                       self.form.chamferLength]:
            widget.setEnabled(not taper)
        self.form.compoundAngle.setToolTip(
            FreeCAD.Qt.translate(
                "TurnThread", "Taper threads are fed in radially, the compound angle is unused"
            )
            if taper
            else FreeCAD.Qt.translate(
                "TurnThread", "Angle successive passes are offset along (G76 Q)"
            )
        )
        tip = (
            ""
            if custom
            else FreeCAD.Qt.translate(
                "TurnThread", "Taken from the thread table, select Custom to edit"
            )
        )
        self.form.pitch.setToolTip(tip)
        self.form.majorDiameter.setToolTip(tip)

    def updateSummary(self, obj):
        """updateSummary(obj) ... show the resulting diameters."""
        pitch = obj.Pitch.Value

        if obj.Proxy.isTaper(obj):
            length = obj.StartDepth.Value - obj.FinalDepth.Value
            crestStart = obj.MajorDiameter.Value - obj.CrestAllowance.Value
            crestEnd = crestStart + obj.TaperRatio * length
            height = obj.Proxy.threadHeight(obj, pitch)
            text = "cone ⌀%.3f at the start to ⌀%.3f at the end    depth %.3f" % (
                crestStart,
                crestEnd,
                height,
            )
        else:
            try:
                driveLine, crest, root, _i, k = obj.Proxy.threadGeometry(obj)
            except Exception:  # noqa: BLE001 - the panel must never block on this
                self.form.summary.setText("")
                return

            text = "drive line ⌀%.3f    crest ⌀%.3f    root ⌀%.3f    depth %.3f" % (
                driveLine,
                crest,
                root,
                k,
            )

        maxFeed = obj.MaxAxialFeed.Value
        if maxFeed > 0 and pitch > 0:
            maxSpeed = maxFeed * 60.0 / pitch
            needed = obj.ToolController.SpindleSpeed * pitch if obj.ToolController else 0.0
            warn = "  ← over the axis limit" if needed > maxFeed * 60.0 else ""
            text += "\nspindle at most %.0f rev/min for this pitch%s" % (maxSpeed, warn)

        self.form.summary.setText(text)

    def getSignalsForUpdate(self, obj):
        """getSignalsForUpdate(obj) ... signals that trigger a recompute."""
        signals = []
        signals.append(self.form.threadForm.currentIndexChanged)
        signals.append(self.form.threadSize.currentIndexChanged)
        signals.append(self.form.taperRatio.valueChanged)
        signals.append(self.form.pitch.valueChanged)
        signals.append(self.form.majorDiameter.valueChanged)
        signals.append(self.form.threadLength.valueChanged)
        signals.append(self.form.crestAllowance.valueChanged)
        signals.append(self.form.xClearance.valueChanged)
        signals.append(self.form.firstPass.valueChanged)
        signals.append(self.form.infeedMode.currentIndexChanged)
        signals.append(self.form.compoundAngle.valueChanged)
        signals.append(self.form.springPasses.valueChanged)
        signals.append(self.form.threadExit.currentIndexChanged)
        signals.append(self.form.chamferLength.valueChanged)
        signals.append(self.form.maxAxialFeed.valueChanged)
        signals.append(self.form.internalThread.stateChanged)
        signals.append(self.form.toolController.currentIndexChanged)
        signals.append(self.form.coolantController.currentIndexChanged)
        return signals

    def pageUpdateData(self, obj, prop):
        if not self.updating and prop in ["ThreadSize", "Pitch", "MajorDiameter"]:
            self.setFields(obj)


Command = PathOpGui.SetupOperation(
    "TurnThread",
    PathTurnThread.Create,
    TaskPanelOpPage,
    "CAM-TurnThread",
    QtCore.QT_TRANSLATE_NOOP("PathTurnThread", "Turn Thread"),
    QtCore.QT_TRANSLATE_NOOP(
        "PathTurnThread", "Creates a single point threading operation using the G76 cycle"
    ),
    PathTurnThread.SetupProperties,
)

FreeCAD.Console.PrintLog("Loading PathTurnThreadGui... done\n")
