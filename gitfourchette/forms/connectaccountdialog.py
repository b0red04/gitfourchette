import logging

from gitfourchette import settings
from gitfourchette.forms.brandeddialog import convertToBrandedDialog
from gitfourchette.hosting import get_provider
from gitfourchette.hosting.apiclient import ApiClient
from gitfourchette.hosting.models import HostingAccount
from gitfourchette.hosting.tokenstore import TokenStore
from gitfourchette.localization import *
from gitfourchette.qt import *
from gitfourchette.toolbox import *

logger = logging.getLogger(__name__)


class ConnectAccountDialog(QDialog):
    accountConnected = Signal(dict)

    def __init__(self, provider_name: str, parent: QWidget):
        super().__init__(parent)
        self._provider = get_provider(provider_name)
        self._token_store = TokenStore.instance()
        self._validated_account: HostingAccount | None = None
        self._validated_token: str = ""

        self.setWindowTitle(_("Connect {0} Account", self._provider.name))
        self.setMinimumWidth(500)

        self._api_client = ApiClient(self)

        layout = QVBoxLayout(self)

        provider_label = QLabel(
            "<h3>" + escape(_("Connect to {0}", self._provider.name)) + "</h3>"
        )
        layout.addWidget(provider_label)

        instructions = QLabel(
            _("Generate a Personal Access Token on {0} and paste it below.", self._provider.name)
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        scopes_label = QLabel(
            "<b>" + _("Required permissions:") + "</b> " + escape(self._provider.token_scopes_description)
        )
        scopes_label.setWordWrap(True)
        layout.addWidget(scopes_label)

        token_link = QLabel(
            f"<a href='{self._provider.token_help_url}'>"
            + escape(_("Open {0} token settings", self._provider.name))
            + "</a>"
        )
        token_link.setOpenExternalLinks(True)
        layout.addWidget(token_link)

        layout.addSpacing(8)

        token_row = QHBoxLayout()
        token_label = QLabel(_("Token:"))
        self._token_edit = QLineEdit()
        self._token_edit.setPlaceholderText(_("Paste your Personal Access Token here"))
        self._token_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self._show_token_btn = QPushButton(_("Show"))
        self._show_token_btn.setCheckable(True)
        self._show_token_btn.setFixedWidth(70)
        self._show_token_btn.clicked.connect(self._toggleTokenVisibility)

        token_row.addWidget(token_label)
        token_row.addWidget(self._token_edit, 1)
        token_row.addWidget(self._show_token_btn)
        layout.addLayout(token_row)

        layout.addSpacing(8)

        status_row = QHBoxLayout()
        self._status_label = QLabel("")
        self._status_label.setWordWrap(True)
        status_row.addWidget(self._status_label, 1)
        layout.addLayout(status_row)

        layout.addSpacing(8)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._connect_btn = btn_box.button(QDialogButtonBox.StandardButton.Ok)
        self._connect_btn.setText(_("Validate && Connect"))
        self._connect_btn.setEnabled(False)
        self._connect_btn.clicked.connect(self._onValidateAndConnect)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self._token_edit.textChanged.connect(self._onTokenChanged)

        convertToBrandedDialog(self)

    def _toggleTokenVisibility(self, checked: bool):
        if checked:
            self._token_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._show_token_btn.setText(_("Hide"))
        else:
            self._token_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._show_token_btn.setText(_("Show"))

    def _onTokenChanged(self, text: str):
        self._validated_account = None
        self._validated_token = ""
        self._connect_btn.setEnabled(len(text.strip()) > 0)
        self._status_label.setText("")

    def _setBusy(self, busy: bool):
        self._token_edit.setEnabled(not busy)
        self._connect_btn.setEnabled(not busy)
        if busy:
            self._status_label.setText(_("Validating token…"))

    def _onValidateAndConnect(self):
        token = self._token_edit.text().strip()
        if not token:
            return

        self._setBusy(True)
        headers = self._provider.validate_token_headers(token)
        url = self._provider.user_info_url()
        self._api_client.get(url, headers, callback=lambda resp: self._onValidateResponse(resp, token))

    def _onValidateResponse(self, resp, token: str):
        self._setBusy(False)

        if resp.status_code == 401:
            self._status_label.setText(_("Invalid token. Please check and try again."))
            QApplication.beep()
            return

        if resp.status_code == 403:
            self._status_label.setText(_("Token does not have the required permissions."))
            QApplication.beep()
            return

        if not resp.ok:
            self._status_label.setText(
                _("Error: {0} (HTTP {1})", resp.data.get("message", "Unknown error"), resp.status_code)
            )
            QApplication.beep()
            return

        try:
            account = self._provider.parse_user_response(resp.data)
        except Exception as e:
            self._status_label.setText(_("Error parsing user info: {0}", str(e)))
            return

        self._validated_account = account
        self._validated_token = token

        self._status_label.setText(
            _("Connected as <b>{0}</b> ({1}). Click Connect to save.",
              escape(account.display_name), escape(account.username))
        )
        self._connect_btn.setText(_("Connect"))
        self._connect_btn.setEnabled(True)
        self._connect_btn.clicked.disconnect()

        self._connect_btn.clicked.connect(self._onConnect)

    def _onConnect(self):
        if not self._validated_account or not self._validated_token:
            return

        account = self._validated_account
        token = self._validated_token

        self._token_store.store(account.provider, account.username, token)

        account_dict = account.to_dict()
        settings.accounts.add_account(account_dict)
        settings.accounts.write()

        self.accountConnected.emit(account_dict)
        self.accept()
