import urllib.parse

from gitfourchette.hosting.models import HostingAccount, RemoteRepo
from gitfourchette.hosting.provider import HostingProvider


class GitHubProvider(HostingProvider):
    @property
    def name(self) -> str:
        return "GitHub"

    @property
    def api_base_url(self) -> str:
        return "https://api.github.com"

    @property
    def token_help_url(self) -> str:
        return "https://github.com/settings/tokens"

    @property
    def token_scopes_description(self) -> str:
        return "repo (full control of private repositories), read:org (read org membership)"

    def validate_token_headers(self, token: str) -> dict:
        return self.default_headers(token)

    def user_info_url(self) -> str:
        return f"{self.api_base_url}/user"

    def parse_user_response(self, data: dict) -> HostingAccount:
        return HostingAccount(
            provider="github",
            username=data.get("login", ""),
            display_name=data.get("name", "") or data.get("login", ""),
            avatar_url=data.get("avatar_url", ""),
            account_id=data.get("id", 0),
        )

    def list_repos_url(self, page: int = 1, per_page: int = 30, sort: str = "updated") -> str:
        params = urllib.parse.urlencode({
            "page": page,
            "per_page": per_page,
            "sort": sort,
            "direction": "desc",
        })
        return f"{self.api_base_url}/user/repos?{params}"

    def user_orgs_url(self, page: int = 1, per_page: int = 100) -> str:
        params = urllib.parse.urlencode({
            "page": page,
            "per_page": per_page,
        })
        return f"{self.api_base_url}/user/orgs?{params}"

    def org_repos_url(self, org: str, page: int = 1, per_page: int = 30, sort: str = "updated") -> str:
        params = urllib.parse.urlencode({
            "page": page,
            "per_page": per_page,
            "sort": sort,
            "direction": "desc",
        })
        return f"{self.api_base_url}/orgs/{org}/repos?{params}"

    def parse_org_response(self, data: dict) -> dict:
        return {
            "login": data.get("login", ""),
            "display_name": data.get("name", "") or data.get("login", ""),
            "avatar_url": data.get("avatar_url", ""),
        }

    def list_repos_headers(self, token: str) -> dict:
        return self.default_headers(token)

    def parse_repo_response(self, data: dict) -> RemoteRepo:
        return RemoteRepo(
            name=data.get("name", ""),
            full_name=data.get("full_name", ""),
            description=data.get("description", "") or "",
            html_url=data.get("html_url", ""),
            clone_url=data.get("clone_url", ""),
            ssh_url=data.get("ssh_url", ""),
            is_private=data.get("private", False),
            is_fork=data.get("fork", False),
            stars=data.get("stargazers_count", 0),
            updated_at=data.get("updated_at", ""),
            language=data.get("language", "") or "",
            default_branch=data.get("default_branch", "main"),
        )

    def parse_link_header(self, link_header: str) -> dict:
        result = {}
        if not link_header:
            return result
        for part in link_header.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                url_section, rel_section = part.split(";", 1)
                url = url_section.strip().strip("<>")
                rel = rel_section.strip()
                if rel.startswith('rel="'):
                    rel_name = rel[5:-1]
                    result[rel_name] = url
            except (ValueError, IndexError):
                continue
        return result
