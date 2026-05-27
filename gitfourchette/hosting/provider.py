import abc

from gitfourchette.hosting.models import HostingAccount, RemoteRepo


class HostingProvider(abc.ABC):
    @property
    @abc.abstractmethod
    def name(self) -> str: ...

    @property
    @abc.abstractmethod
    def api_base_url(self) -> str: ...

    @property
    @abc.abstractmethod
    def token_help_url(self) -> str: ...

    @property
    @abc.abstractmethod
    def token_scopes_description(self) -> str: ...

    @abc.abstractmethod
    def validate_token_headers(self, token: str) -> dict: ...

    @abc.abstractmethod
    def user_info_url(self) -> str: ...

    @abc.abstractmethod
    def parse_user_response(self, data: dict) -> HostingAccount: ...

    @abc.abstractmethod
    def list_repos_url(self, page: int, per_page: int, sort: str) -> str: ...

    @abc.abstractmethod
    def list_repos_headers(self, token: str) -> dict: ...

    @abc.abstractmethod
    def parse_repo_response(self, data: dict) -> RemoteRepo: ...

    @abc.abstractmethod
    def parse_link_header(self, link_header: str) -> dict: ...

    def default_headers(self, token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
