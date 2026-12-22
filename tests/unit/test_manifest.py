"""
Release manifests under utilities/manifests/ are temporary, so these tests write their own
rather than loading one from there.
"""

import yaml

from cosmoslib.manifest import find_manifests, load_manifest

SUBSETS_SOURCE = {"file": "curation/subsets.xlsx", "range": "Subsets"}


def _load(tmp_path, **overrides):
    data = {
        "release": "20990101_r99",
        "domain": "sdtm",
        "out_folder": "yaml/20990101_r99/sdtm",
        "jobs": [{"excel_file": "curation/one.xlsx", "range": "ONE"}],
    }
    data.update(overrides)
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return load_manifest(str(path))


def test_manifest_defaults_apply_to_every_job(tmp_path):
    manifest = _load(
        tmp_path,
        package="20990101",
        override_package_date="2099-01-01",
        subsets_source=SUBSETS_SOURCE,
        check_relationships=False,
        jobs=[
            {"excel_file": "curation/one.xlsx", "range": "ONE", "type": ""},
            {"excel_file": "curation/two.xlsx", "range": "TWO", "type": "is"},
        ],
    )
    assert manifest.release == "20990101_r99"
    assert manifest.domain == "sdtm"
    assert [(job.excel_file, job.range, job.type) for job in manifest.jobs] == [
        ("curation/one.xlsx", "ONE", ""),
        ("curation/two.xlsx", "TWO", "is"),
    ]
    for job in manifest.jobs:
        assert job.package == "20990101"
        assert job.override_package_date == "2099-01-01"
        assert job.out_folder == "yaml/20990101_r99/sdtm"
        assert job.subsets_source == SUBSETS_SOURCE
        assert job.check_relationships is False


def test_optional_job_settings_have_fallbacks(tmp_path):
    job = _load(tmp_path).jobs[0]
    assert job.type == ""
    assert job.package == ""
    assert job.override_package_date == ""
    assert job.select is None
    assert job.subsets_source is None
    assert job.check_relationships is True
    assert job.debug is False


def test_job_level_override_wins_over_manifest_default(tmp_path):
    manifest = _load(
        tmp_path,
        check_relationships=True,
        jobs=[
            {
                "excel_file": "curation/one.xlsx",
                "range": "ONE",
                "out_folder": "yaml/other/sdtm",
                "check_relationships": False,
            },
            {"excel_file": "curation/two.xlsx", "range": "TWO"},
        ],
    )
    overridden, default = manifest.jobs
    assert overridden.out_folder == "yaml/other/sdtm"
    assert overridden.check_relationships is False
    assert default.out_folder == "yaml/20990101_r99/sdtm"
    assert default.check_relationships is True


def test_find_manifests_returns_sorted_yaml_for_one_domain(tmp_path):
    for name in ("bc/b.yaml", "bc/a.yaml", "bc/notes.txt", "sdtm/c.yaml"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    assert find_manifests(str(tmp_path), "bc") == [str(tmp_path / "bc" / "a.yaml"), str(tmp_path / "bc" / "b.yaml")]
