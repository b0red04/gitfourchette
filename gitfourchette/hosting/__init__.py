from gitfourchette.hosting.github_provider import GitHubProvider

PROVIDERS = {
    "github": GitHubProvider,
}


def get_provider(name: str):
    cls = PROVIDERS.get(name)
    if cls is None:
        raise ValueError(f"Unknown hosting provider: {name}")
    return cls()
