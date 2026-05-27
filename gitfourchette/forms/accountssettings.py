import logging

from gitfourchette import settings
from gitfourchette.hosting import PROVIDERS
from gitfourchette.hosting.models import HostingAccount
from gitfourchette.hosting.tokenstore import TokenStore
from gitfourchette.localization import *
from gitfourchette.qt import *
from gitfourchette.toolbox import *

logger = logging.getLogger(__name__)


class AccountsSettingsWidget(QWidget):
    accountsChanged = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._token_store = TokenStore.instance()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        if not HAS_QTNETWORK:
            label = QLabel(
                _("QtNetwork is not available. Account connectivity requires QtNetwork.")
            )
            label.setWordWrap(True)
            layout.addWidget(label)
            return

        accounts_label = QLabel(_("Connected accounts:"))
        layout.addWidget(accounts_label)

        self._list_widget = QListWidget()
        self._list_widget.setMinimumHeight(120)
        self._list_widget.setMaximumHeight(250)
        layout.addWidget(self._list_widget)

        btn_row = QHBoxLayout()

        self._add_menu = QMenu(self)
        for provider_name, provider_cls in PROVIDERS.items():
            provider = provider_cls()
            action = self._add_menu.addAction(provider.name)
            action.triggered.connect(lambda checked, pn=provider_name: self._addAccount(pn))

        self._add_btn = QPushButton(_("Add Account"))
        self._add_btn.setMenu(self._add_menu)
        btn_row.addWidget(self._add_btn)

        self._remove_btn = QPushButton(_("Remove Account"))
        self._remove_btn.setEnabled(False)
        self._remove_btn.clicked.connect(self._removeAccount)
        btn_row.addWidget(self._remove_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        self._storage_label = QLabel()
        self._storage_label.setWordWrap(True)
        self._updateStorageLabel()
        layout.addWidget(self._storage_label)

        self._list_widget.currentRowChanged.connect(self._onSelectionChanged)

        self._refreshList()

    def _updateStorageLabel(self):
        if self._token_store.uses_keyring():
            self._storage_label.setText(
                "<i>" + _("Tokens are stored securely in your system keyring.") + "</i>"
            )
        else:
            self._storage_label.setText(
                "<i>" + _("Install the 'keyring' Python package for secure token storage.") + "</i>"
            )

    def _refreshList(self):
        self._list_widget.clear()
        for account_dict in settings.accounts.get_accounts():
            try:
                account = HostingAccount.from_dict(account_dict)
            except (KeyError, TypeError):
                continue

            provider = PROVIDERS.get(account.provider)
            provider_name = provider().name if provider else account.provider

            item_text = f"{account.display_name} ({account.username}) — {provider_name}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, account_dict)

            if account.avatar_url:
                item.setToolTip(f"<img src='{account.avatar_url}' width=32> {escape(account.username)}")

            self._list_widget.addItem(item)

        self._remove_btn.setEnabled(self._list_widget.count() > 0)

    def _onSelectionChanged(self, row: int):
        self._remove_btn.setEnabled(row >= 0)

    def _addAccount(self, provider_name: str):
        from gitfourchette.forms.connectaccountdialog import ConnectAccountDialog

        dlg = ConnectAccountDialog(provider_name, self)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.accountConnected.connect(self._onAccountConnected)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.show()

    def _onAccountConnected(self, account_dict: dict):
        self._refreshList()
        self.accountsChanged.emit()

    def _removeAccount(self):
        row = self._list_widget.currentRow()
        if row < 0:
            return

        item = self._list_widget.item(row)
        account_dict = item.data(Qt.ItemDataRole.UserRole)
        provider = account_dict.get("provider", "")
        username = account_dict.get("username", "")

        provider_cls = PROVIDERS.get(provider)
        provider_name = provider_cls().name if provider_cls else provider

        text = _("Remove the connection to {0} account {1}?", provider_name, username)
        reply = QMessageBox.question(
            self, _("Remove Account"), text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._token_store.delete(provider, username)
        settings.accounts.remove_account(provider, username)
        settings.accounts.write()

        self._refreshList()
        self.accountsChanged.emit()
