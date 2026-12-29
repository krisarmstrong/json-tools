"""Exercise YAML conversions through the CLI."""

import json
import sys
from pathlib import Path

import pytest
import yaml
from defusedxml.ElementTree import fromstring

from json_tools import __main__ as cli


def run(monkeypatch: pytest.MonkeyPatch, src: Path, dst: Path, *flags: str) -> int:
    monkeypatch.setattr(sys, "argv", ["json-tools", "-i", str(src), "-o", str(dst), *flags])
    return cli.main()


def test_json_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, converted, dst = (tmp_path / name for name in ("in.json", "data.YML", "out.json"))
    data = {"clé": [None, 42, False, "2024-01-03", {"nested": "yes"}]}
    src.write_text(json.dumps(data), encoding="utf-8")
    assert run(monkeypatch, src, converted) == 0
    assert yaml.safe_load(converted.read_text(encoding="utf-8")) == data
    assert run(monkeypatch, converted, dst) == 0
    assert json.loads(dst.read_text(encoding="utf-8")) == data


def test_csv_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, converted, dst = (tmp_path / name for name in ("in.csv", "data.yaml", "out.csv"))
    rows = "name;id\nZoë;003\n"
    src.write_text(rows, encoding="utf-16")
    flags = ("--delimiter", ";", "--encoding", "utf-16")
    assert run(monkeypatch, src, converted, *flags) == 0
    assert yaml.safe_load(converted.read_text(encoding="utf-16")) == [{"name": "Zoë", "id": "003"}]
    assert run(monkeypatch, converted, dst, *flags) == 0
    assert dst.read_text(encoding="utf-16") == rows


def test_xml_shortcuts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, converted, dst = (tmp_path / name for name in ("in.txt", "data.txt", "out.txt"))
    src.write_text("<root><v>one</v><v>two</v></root>", encoding="utf-8")
    assert run(monkeypatch, src, converted, "--xml-to-yaml") == 0
    assert yaml.safe_load(converted.read_text(encoding="utf-8")) == {"root": {"v": ["one", "two"]}}
    assert run(monkeypatch, converted, dst, "--yaml-to-xml") == 0
    root = fromstring(dst.read_text(encoding="utf-8"))
    assert root.tag == "root"
    assert [element.text for element in root.findall("v")] == ["one", "two"]


def test_yaml_alias_and_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, converted, dst = (tmp_path / name for name in ("in.txt", "data.yaml", "out.json"))
    src.write_text("first: &rec {day: 2026-01-02}\ncopy: *rec\n", encoding="utf-8")
    assert run(monkeypatch, src, converted, "--from", "yaml", "--to", "yaml") == 0
    assert run(monkeypatch, converted, dst) == 0
    value = {"day": "2026-01-02"}
    assert json.loads(dst.read_text(encoding="utf-8")) == {"first": value, "copy": value}


@pytest.mark.parametrize(
    ("payload", "target"),
    [
        ("!unknown data", "json"),
        ("first: 1\nsecond: 2", "xml"),
        ("[1]", "xml"),
        ("key: value", "csv"),
        ("[1]", "csv"),
        ("&loop [*loop]", "json"),
        ("1: true", "json"),
        ("!!set {a, b}", "json"),
        (".inf", "json"),
    ],
)
def test_invalid_input_preserves_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: str, target: str
) -> None:
    src, dst = tmp_path / "in.yml", tmp_path / f"out.{target}"
    src.write_text(payload, encoding="utf-8")
    dst.write_text("unchanged", encoding="utf-8")
    assert run(monkeypatch, src, dst) == 1
    assert dst.read_text(encoding="utf-8") == "unchanged"


def test_nel_keys_and_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, converted, dst = (tmp_path / name for name in ("in.json", "data.yaml", "out.json"))
    data = {"a\x85b": "one\x85two", "a b": "café"}
    src.write_text(json.dumps(data), encoding="utf-8")
    assert run(monkeypatch, src, converted) == 0
    assert run(monkeypatch, converted, dst) == 0
    assert json.loads(dst.read_text(encoding="utf-8")) == data


@pytest.mark.parametrize("target", ["json", "csv", "xml"])
def test_alias_budget_preserves_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    # Use a small budget and ordinary repeated values instead of a large fixture.
    rows = "- &item {name: sample}\n- *item\n"
    src, dst = tmp_path / "in.yml", tmp_path / f"out.{target}"
    src.write_text("row:\n" + rows if target == "xml" else rows, encoding="utf-8")
    dst.write_text("unchanged", encoding="utf-8")
    monkeypatch.setattr(cli.converters, "_yaml_expansion_limit", lambda _: 20)
    assert run(monkeypatch, src, dst) == 1
    assert dst.read_text(encoding="utf-8") == "unchanged"
