import dataclasses


@dataclasses.dataclass
class HostingAccount:
    provider: str
    username: str
    display_name: str
    avatar_url: str
    account_id: int

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "username": self.username,
            "display_name": self.display_name,
            "avatar_url": self.avatar_url,
            "account_id": self.account_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "HostingAccount":
        return cls(
            provider=d["provider"],
            username=d["username"],
            display_name=d.get("display_name", ""),
            avatar_url=d.get("avatar_url", ""),
            account_id=d.get("account_id", 0),
        )


@dataclasses.dataclass
class RemoteRepo:
    name: str
    full_name: str
    description: str
    html_url: str
    clone_url: str
    ssh_url: str
    is_private: bool
    is_fork: bool
    stars: int
    updated_at: str
    language: str
    default_branch: str
