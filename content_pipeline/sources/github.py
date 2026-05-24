"""GitHub release and issue source adapter."""

from __future__ import annotations

import json
import os
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from content_pipeline.models import SourceItem
from content_pipeline.sources.base import SourceAdapter


class GitHubSourceAdapter(SourceAdapter):
    """Fetch public GitHub releases and optionally issues for watched repos."""

    def __init__(self, name: str, repos: list[str], include_issues: bool = False, timeout: float = 12.0) -> None:
        super().__init__(name=name, source_type="github")
        self.repos = repos
        self.include_issues = include_issues
        self.timeout = timeout

    def fetch(self) -> Iterable[SourceItem]:
        for repo in self.repos:
            _validate_repo(repo)
            yield from self._fetch_releases(repo)
            if self.include_issues:
                yield from self._fetch_issues(repo)

    def _get_json(self, url: str) -> list[dict]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "benthic-content-pipeline/0.1",
        }
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Failed to fetch GitHub URL {url}: {exc}") from exc

    def _fetch_releases(self, repo: str) -> Iterable[SourceItem]:
        url = f"https://api.github.com/repos/{repo}/releases?per_page=5"
        for release in self._get_json(url):
            yield SourceItem(
                source_name=self.name,
                source_type="github_release",
                title=f"{repo} release: {release.get('name') or release.get('tag_name') or 'untitled'}",
                url=release.get("html_url", ""),
                author=(release.get("author") or {}).get("login", ""),
                content=release.get("body", "") or "",
                published_at=release.get("published_at", "") or release.get("created_at", ""),
                external_id=str(release.get("id", "")),
                raw={"repo": repo, "kind": "release"},
            )

    def _fetch_issues(self, repo: str) -> Iterable[SourceItem]:
        url = f"https://api.github.com/repos/{repo}/issues?state=open&per_page=5"
        for issue in self._get_json(url):
            if "pull_request" in issue:
                continue
            yield SourceItem(
                source_name=self.name,
                source_type="github_issue",
                title=f"{repo} issue: {issue.get('title', 'untitled')}",
                url=issue.get("html_url", ""),
                author=(issue.get("user") or {}).get("login", ""),
                content=issue.get("body", "") or "",
                published_at=issue.get("created_at", ""),
                external_id=str(issue.get("id", "")),
                raw={"repo": repo, "kind": "issue"},
            )


def _validate_repo(repo: str) -> None:
    """Ensure repo identifiers cannot inject paths outside owner/name."""

    parts = repo.split("/")
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"GitHub repo must be owner/name: {repo}")
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")
    if any(any(char not in allowed for char in part) for part in parts):
        raise ValueError(f"GitHub repo contains unsupported characters: {repo}")
