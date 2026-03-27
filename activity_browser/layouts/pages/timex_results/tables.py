from logging import getLogger

import pandas as pd
from qtpy import QtCore, QtWidgets

from activity_browser.utils import savefilepath

log = getLogger(__name__)


class PandasTableModel(QtCore.QAbstractTableModel):
    """Simple table model backed by a pandas DataFrame."""

    def __init__(self, df: pd.DataFrame = None, parent=None):
        super().__init__(parent)
        self._df = df if df is not None else pd.DataFrame()

    def rowCount(self, parent=None):
        return self._df.shape[0]

    def columnCount(self, parent=None):
        return self._df.shape[1]

    def data(self, index, role=QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == QtCore.Qt.DisplayRole:
            value = self._df.iloc[index.row(), index.column()]
            if isinstance(value, float):
                return f"{value:.6g}"
            return str(value)
        return None

    def headerData(self, section, orientation, role=QtCore.Qt.DisplayRole):
        if role != QtCore.Qt.DisplayRole:
            return None
        if orientation == QtCore.Qt.Horizontal:
            return str(self._df.columns[section])
        return str(section)

    def update_dataframe(self, df: pd.DataFrame):
        self.beginResetModel()
        self._df = df if df is not None else pd.DataFrame()
        self.endResetModel()

    def to_csv(self):
        filepath = savefilepath(
            default_file_name="timex_data", file_filter="CSV (*.csv)"
        )
        if filepath:
            if not filepath.endswith(".csv"):
                filepath += ".csv"
            self._df.to_csv(filepath, index=False)


class TimexDataFrameView(QtWidgets.QTableView):
    """Table view for TimEx DataFrames with sorting and export."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.horizontalHeader().setStretchLastSection(True)
        self._model = PandasTableModel(parent=self)
        self._proxy = QtCore.QSortFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self.setModel(self._proxy)

    def set_dataframe(self, df: pd.DataFrame):
        self._model.update_dataframe(df)
        self.resizeColumnsToContents()

    def export_csv(self):
        self._model.to_csv()
