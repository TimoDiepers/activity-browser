# -*- coding: utf-8 -*-
from qtpy import QtWidgets

from activity_browser import actions


class TemporalDistributionDelegate(QtWidgets.QStyledItemDelegate):
    """Delegate for the temporal distribution column in exchange tables.
    Displays a summary of the temporal distribution and opens a dialog on click.
    """

    def displayText(self, value, locale):
        if value is None or value == "":
            return ""
        if isinstance(value, str):
            return value
        return str(value)

    def createEditor(self, parent, option, index):
        """Open the temporal distribution dialog instead of inline editing."""
        item = index.internalPointer()
        if hasattr(item, "exchange"):
            actions.ExchangeTemporalDistributionModify.run([item.exchange])
        return None

    def setEditorData(self, editor, index):
        pass

    def setModelData(self, editor, model, index):
        pass
