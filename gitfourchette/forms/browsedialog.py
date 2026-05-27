import logging

from gitfourchette import settings
from gitfourchette.forms.brandeddialog import convertToBrandedDialog
from gitfourchette.hosting import PROVIDERS, get_provider
from gitfourchette.hosting.apiclient import ApiClient
from gitfourchette.hosting.models import HostingAccount, RemoteRepo
from gitfourchette.hosting.tokenstore import TokenStore
from gitfourchette.localization import *
from gitfourchette.qt import *
from gitfourchette.toolbox import *

logger = logging.getLogger(__name__)


class BrowseReposDialog(QDialog):
    cloneRequested = Signal(str)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._token_store = TokenStore.instance()
        self._api_client = ApiClient(self)
        self._repos: list[RemoteRepo] = []
        self._pending_orgs: list[str] = []
        self._current_page = 1
        self._has_next_page = False
        self._current_provider = None
        self._current_token = ""
        self._loading_phase = "user"

        self.setWindowTitle(_("Browse Remote Repositories"))
        self.setMinimumSize(700, 500)

        layout = QVBoxLayout(self)

        account_row = QHBoxLayout()
        account_label = QLabel(_("Account:"))
        account_row.addWidget(account_label)

        self._account_combo = QComboBox()
        self._populateAccountCombo()
        self._account_combo.currentIndexChanged.connect(self._onAccountChanged)
        account_row.addWidget(self._account_combo, 1)
        layout.addLayout(account_row)

        filter_row = QHBoxLayout()
        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText(_("Filter repositories…"))
        self._filter_edit.textChanged.connect(self._onFilterChanged)
        filter_row.addWidget(self._filter_edit, 1)
        layout.addLayout(filter_row)

        self._tree = QTreeWidget()
        self._tree.setHeaderLabels([
            _("Name"), _("Description"), _("Language"), _("Visibility"), _("Updated")
        ])
        self._tree.setSortingEnabled(True)
        self._tree.setRootIsDecorated(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setColumnWidth(0, 200)
        self._tree.setColumnWidth(1, 300)
        self._tree.setColumnWidth(2, 80)
        self._tree.setColumnWidth(3, 70)
        self._tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._tree.itemDoubleClicked.connect(self._onItemDoubleClicked)
        self._tree.itemSelectionChanged.connect(self._onSelectionChanged)
        layout.addWidget(self._tree, 1)

        btn_row = QHBoxLayout()

        self._load_more_btn = QPushButton(_("Load More"))
        self._load_more_btn.setEnabled(False)
        self._load_more_btn.clicked.connect(self._loadMore)
        btn_row.addWidget(self._load_more_btn)

        self._refresh_btn = QPushButton(_("Refresh"))
        self._refresh_btn.clicked.connect(self._refresh)
        btn_row.addWidget(self._refresh_btn)

        btn_row.addStretch()

        self._clone_btn = QPushButton(_("Clone Repository"))
        self._clone_btn.setIcon(QIcon.fromTheme("download"))
        self._clone_btn.setEnabled(False)
        self._clone_btn.clicked.connect(self._onCloneClicked)
        btn_row.addWidget(self._clone_btn)

        self._open_browser_btn = QPushButton(_("Open in Browser"))
        self._open_browser_btn.clicked.connect(self._onOpenInBrowser)
        self._open_browser_btn.setEnabled(False)
        btn_row.addWidget(self._open_browser_btn)

        close_btn = QPushButton(_("Close"))
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

        self._status_label = QLabel("")
        layout.addWidget(self._status_label)

        convertToBrandedDialog(self)

        if self._account_combo.count() > 0:
            self._onAccountChanged(0)

    def _populateAccountCombo(self):
        self._account_combo.clear()
        for account_dict in settings.accounts.get_accounts():
            try:
                account = HostingAccount.from_dict(account_dict)
            except (KeyError, TypeError):
                continue
            provider_cls = PROVIDERS.get(account.provider)
            provider_name = provider_cls().name if provider_cls else account.provider
            display = f"{account.display_name} ({provider_name})"
            self._account_combo.addItem(display, account_dict)

    def _onAccountChanged(self, index: int):
        if index < 0:
            self._current_provider = None
            self._current_token = ""
            self._tree.clear()
            return

        account_dict = self._account_combo.itemData(index)
        if not account_dict:
            return

        provider_name = account_dict.get("provider", "")
        username = account_dict.get("username", "")

        self._current_provider = get_provider(provider_name)
        self._current_token = self._token_store.retrieve(provider_name, username) or ""
        self._repos.clear()
        self._pending_orgs = []
        self._current_page = 1
        self._tree.clear()

        if self._current_token:
            self._fetchUserRepos()
        else:
            self._status_label.setText(_("No token found for this account. Please reconnect."))

    def _fetchUserRepos(self):
        if not self._current_provider or not self._current_token:
            return

        self._loading_phase = "user"
        self._status_label.setText(_("Loading your repositories…"))
        self._setEnabled(False)

        url = self._current_provider.list_repos_url(page=self._current_page, per_page=100)
        headers = self._current_provider.list_repos_headers(self._current_token)
        self._api_client.get(url, headers, callback=self._onUserReposLoaded)

    def _onUserReposLoaded(self, resp):
        if not resp.ok:
            self._setEnabled(True)
            self._status_label.setText(
                _("Error loading repositories (HTTP {0}): {1}",
                  resp.status_code, resp.data.get("message", "Unknown error"))
            )
            return

        self._parseRepoPage(resp)

        link_header = resp.headers.get("Link", "")
        links = self._current_provider.parse_link_header(link_header)
        self._has_next_page = "next" in links

        if self._has_next_page:
            self._current_page += 1
            url = self._current_provider.list_repos_url(page=self._current_page, per_page=100)
            headers = self._current_provider.list_repos_headers(self._current_token)
            self._api_client.get(url, headers, callback=self._onUserReposLoaded)
            return

        self._populateTree()
        self._status_label.setText(
            _n("{n} personal repository loaded.", "{n} personal repositories loaded.", len(self._repos))
        )

        self._fetchOrgs()

    def _fetchOrgs(self):
        if not hasattr(self._current_provider, 'user_orgs_url'):
            self._setEnabled(True)
            self._status_label.setText(
                _n("{n} repository loaded.", "{n} repositories loaded.", len(self._repos))
            )
            return

        self._loading_phase = "orgs"
        self._status_label.setText(_("Loading organizations…"))

        url = self._current_provider.user_orgs_url()
        headers = self._current_provider.list_repos_headers(self._current_token)
        self._api_client.get(url, headers, callback=self._onOrgsLoaded)

    def _onOrgsLoaded(self, resp):
        if not resp.ok:
            self._finishLoading()
            return

        orgs_data = resp.data if isinstance(resp.data, list) else []
        self._pending_orgs = []

        for org_data in orgs_data:
            try:
                org_info = self._current_provider.parse_org_response(org_data)
                login = org_info.get("login", "")
                if login:
                    self._pending_orgs.append(login)
            except Exception:
                continue

        if self._pending_orgs:
            self._fetchNextOrgRepos()
        else:
            self._finishLoading()

    def _fetchNextOrgRepos(self):
        if not self._pending_orgs:
            self._finishLoading()
            return

        org = self._pending_orgs.pop(0)
        self._loading_phase = f"org:{org}"
        self._status_label.setText(_("Loading {0} repositories…", org))

        url = self._current_provider.org_repos_url(org, page=1, per_page=100)
        headers = self._current_provider.list_repos_headers(self._current_token)
        self._api_client.get(url, headers, callback=self._onOrgReposLoaded)

    def _onOrgReposLoaded(self, resp):
        if resp.ok:
            self._parseRepoPage(resp)

        if self._pending_orgs:
            self._fetchNextOrgRepos()
        else:
            self._finishLoading()

    def _finishLoading(self):
        self._setEnabled(True)
        self._populateTree()
        self._load_more_btn.setEnabled(False)
        self._status_label.setText(
            _n("{n} repository loaded.", "{n} repositories loaded.", len(self._repos))
        )

    def _parseRepoPage(self, resp):
        repos_data = resp.data if isinstance(resp.data, list) else []
        seen = {r.full_name for r in self._repos}

        for repo_data in repos_data:
            try:
                repo = self._current_provider.parse_repo_response(repo_data)
                if repo.full_name not in seen:
                    self._repos.append(repo)
                    seen.add(repo.full_name)
            except Exception:
                continue

    def _populateTree(self):
        filter_text = self._filter_edit.text().strip().lower()
        self._tree.clear()

        for repo in self._repos:
            if filter_text:
                searchable = f"{repo.full_name} {repo.description} {repo.language}".lower()
                if filter_text not in searchable:
                    continue

            visibility = _("Private") if repo.is_private else _("Public")
            if repo.is_fork:
                visibility += " (fork)"

            item = QTreeWidgetItem([
                repo.full_name,
                repo.description,
                repo.language,
                visibility,
                self._formatDate(repo.updated_at),
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, repo)

            if repo.is_private:
                font = item.font(0)
                font.setItalic(True)
                item.setFont(0, font)

            self._tree.addTopLevelItem(item)

    @staticmethod
    def _formatDate(iso_date: str) -> str:
        if not iso_date:
            return ""
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
            return dt.strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            return iso_date[:10] if len(iso_date) >= 10 else iso_date

    def _onFilterChanged(self, text: str):
        self._populateTree()

    def _onSelectionChanged(self):
        selected = self._tree.selectedItems()
        has_selection = len(selected) > 0
        self._clone_btn.setEnabled(has_selection)
        self._open_browser_btn.setEnabled(has_selection)

    def _onItemDoubleClicked(self, item: QTreeWidgetItem, column: int):
        repo = item.data(0, Qt.ItemDataRole.UserRole)
        if repo:
            self.cloneRequested.emit(repo.clone_url)
            self.close()

    def _onCloneClicked(self):
        selected = self._tree.selectedItems()
        if not selected:
            return
        repo = selected[0].data(0, Qt.ItemDataRole.UserRole)
        if repo:
            self.cloneRequested.emit(repo.clone_url)
            self.close()

    def _onOpenInBrowser(self):
        selected = self._tree.selectedItems()
        if not selected:
            return
        repo = selected[0].data(0, Qt.ItemDataRole.UserRole)
        if repo:
            QDesktopServices.openUrl(QUrl(repo.html_url))

    def _loadMore(self):
        self._current_page += 1
        self._fetchUserRepos()

    def _refresh(self):
        self._repos.clear()
        self._pending_orgs = []
        self._current_page = 1
        self._tree.clear()
        self._fetchUserRepos()

    def _setEnabled(self, enabled: bool):
        self._tree.setEnabled(enabled)
        self._load_more_btn.setEnabled(False)
        self._refresh_btn.setEnabled(enabled)
        self._filter_edit.setEnabled(enabled)
        self._account_combo.setEnabled(enabled)
