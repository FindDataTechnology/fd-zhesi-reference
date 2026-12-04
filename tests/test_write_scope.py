"""工具边界的门 K 写闸（change enforce-line-token-scope-and-iat）。

zhesi 唯一的写路径是 SEP 结果缓存：`line:read` 票可以读（含命中缓存），
但 MUST NOT 落缓存——read 票不写库。共享钥匙/无门路径行为不变。
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from fd_zhesi_reference import auth, tools_sep
from fd_zhesi_reference.line_token import ENV_ISSUER, ENV_LINE, ENV_PEM, LINE_NAME, LineTokenIdentity
from fd_zhesi_reference.sep import SepHit
from tests.test_line_token import ISSUER, _PUB, mint


def _ident(scope: tuple[str, ...]) -> LineTokenIdentity:
    return LineTokenIdentity(
        subject="caller-1", email=None, scope=scope, source=LINE_NAME,
        expires_at=1, jti="j-1",
    )


class _Conn:
    def execute(self, *a, **k):
        return SimpleNamespace(fetchall=lambda: [])

    def close(self):
        pass


def _patch_pipeline(monkeypatch, writes: list[int]):
    t = tools_sep
    monkeypatch.setattr(t, "_settings", SimpleNamespace(connect=lambda: _Conn(), sep_base="x"))
    monkeypatch.setattr(t.schema, "init", lambda conn: None)
    monkeypatch.setattr(t, "_read_cache", lambda conn, term: ([], ""))
    monkeypatch.setattr(t, "_write_cache", lambda conn, term, hits: writes.append(1) or "ts")
    monkeypatch.setattr(t, "_as_of", lambda hits, retrieved_at: {})

    async def _fake_fetch(query, base_url, timeout):
        return "<html></html>"

    monkeypatch.setattr(t, "fetch_search_html", _fake_fetch)
    monkeypatch.setattr(
        t, "parse_search_results",
        lambda html, base_url, limit: [SepHit(title="t", url="u", snippet="s")],
    )


def test_read_token_reads_without_writing_cache(monkeypatch):
    writes: list[int] = []
    _patch_pipeline(monkeypatch, writes)
    monkeypatch.setattr(auth, "current_identity", lambda: _ident(("line:read",)))

    result = asyncio.run(tools_sep.concept_lookup("自由"))
    assert result["results"], "read 票仍应能读"
    assert writes == [], "line:read 票 MUST NOT 写缓存"


def test_write_token_persists_cache(monkeypatch):
    writes: list[int] = []
    _patch_pipeline(monkeypatch, writes)
    monkeypatch.setattr(auth, "current_identity", lambda: _ident(("line:read", "line:write")))

    asyncio.run(tools_sep.concept_lookup("自由"))
    assert writes == [1]


def test_no_identity_persists_cache(monkeypatch):
    """共享钥匙/无门路径恒为 None，行为不变。"""
    writes: list[int] = []
    _patch_pipeline(monkeypatch, writes)
    monkeypatch.setattr(auth, "current_identity", lambda: None)

    asyncio.run(tools_sep.concept_lookup("自由"))
    assert writes == [1]
