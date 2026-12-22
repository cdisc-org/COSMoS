"""
Golden-file regression tests: run the Python converters against a real curation workbook
and diff the result against the YAML published for it (release 20260714_r18). None of the
fields these converters write to YAML depend on a live NCI EVS lookup (see
cosmoslib/bc_converter.py's module docstring) - only the issues log would differ - so these
tests run against a stub ncievs client with no network access at all.

Release manifests, curation workbooks and release YAML are all temporary in this repo, so the
jobs are defined here and the workbooks and expected YAML are frozen copies in tests/fixtures/.
"""

import os

import pytest
import yaml

from cosmoslib.bc_converter import convert_bc_job
from cosmoslib.crf_converter import convert_crf_job
from cosmoslib.enums import build_enum_index
from cosmoslib.issues import IssueLog
from cosmoslib.manifest import ManifestJob
from cosmoslib.sdtm_converter import convert_sdtm_job
from cosmoslib.templates import BC_ISSUE_ID_COLUMNS, CRF_ISSUE_ID_COLUMNS, SDTM_ISSUE_ID_COLUMNS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL_DIR = os.path.join(REPO_ROOT, "model")
FIXTURES_DIR = os.path.join(REPO_ROOT, "tests", "fixtures")
WORKBOOKS_DIR = os.path.join(FIXTURES_DIR, "workbooks")
GOLDEN_BC_DIR = os.path.join(FIXTURES_DIR, "expected", "bc")
GOLDEN_SDTM_DIR = os.path.join(FIXTURES_DIR, "expected", "sdtm")
GOLDEN_CRF_DIR = os.path.join(FIXTURES_DIR, "expected", "crf")

SCHEMA_PATHS = [
    os.path.join(MODEL_DIR, "cosmos_bc_model.yaml"),
    os.path.join(MODEL_DIR, "cosmos_sdtm_model.yaml"),
    os.path.join(MODEL_DIR, "cosmos_crf_model.yaml"),
]


class _StubNCIEVS:
    """No-op NCI EVS client: every lookup a converter can make returns an empty/blank
    result, so these tests exercise zero network access. Fine for golden-file diffing
    because none of these lookups feed the emitted YAML - see the bc_converter module
    docstring."""

    def get_concept_status(self, ncit_code):
        return ""

    def get_shortname(self, ncit_code):
        return ""

    def get_parent_code_shortname(self, ncit_code):
        return ["", ""]

    def get_definitions(self, ncit_code):
        return ["", ""]


class _StubCodelistIndex:
    """No-op codelist/term lookup: every lookup returns blank, so these tests exercise zero
    network access. Fine for golden-file diffing because none of these lookups feed the
    emitted YAML - see the sdtm_converter module docstring (the YAML's codelist/
    submissionValue/assignedTerm fields are all sourced straight from curation, not from a
    live CT lookup)."""

    def get_term_code(self, codelist_conceptid, coded_value):
        return ""

    def get_term_value(self, codelist_conceptid, coded_value_conceptid):
        return ""

    def get_term_preferred_term(self, codelist_conceptid, coded_value_conceptid):
        return ""

    def get_codelist_submissionvalue(self, codelist_conceptid):
        return ""

    def get_codelist_extensible(self, codelist_conceptid):
        return ""


class _StubRelationsIndex:
    """No-op linking-phrase/predicate-term lookup - see _StubCodelistIndex."""

    def get_predicateterm(self, linking_phrase):
        return ""

    def exists_predicaterm_linkingphrase(self, linking_phrase, predicate_term):
        return True

    def exists_predicateterm(self, predicate_term):
        return True


def _r18_job(workbook, sheet, out_folder, **settings):
    return ManifestJob({
        "excel_file": os.path.join(WORKBOOKS_DIR, workbook),
        "range": sheet,
        "package": "20260714",
        "override_package_date": "2026-07-14",
        "out_folder": str(out_folder),
        **settings,
    })


def _r18_sdtm_job(workbook, sheet, out_folder):
    subsets_source = {
        "file": os.path.join(WORKBOOKS_DIR, "BC_Package_R6_LZZT.xlsx"),
        "range": "Subset Codelist Example",
    }
    return _r18_job(workbook, sheet, out_folder, subsets_source=subsets_source, check_relationships=True)


# (workbook in tests/fixtures/workbooks/crf/, sheet, type) for the 20260731 CRF draft
_CRF_DRAFT_SOURCES = [
    ("CRF_AE.xlsx", "CRF_AE", "ae"),
    ("CRF_CM.xlsx", "CRF_CM", "cm"),
    ("CRF_DM.xlsx", "CRF_DM", "dm"),
    ("CRF_DS.xlsx", "CRF_DS", "ds"),
    ("CRF_EC.xlsx", "CRF_EC", "ec"),
    ("CRF_EG_Local.xlsx", "CRF_EG", "eg"),
    ("CRF_IE.xlsx", "CRF_IE", "ie"),
    ("CRF_LB.xlsx", "CRF_LB", "lb"),
    ("CRF_MB.xlsx", "CRF_MB", "mb"),
    ("CRF_MH.xlsx", "CRF_MH", "mh"),
    ("CRF_PR.xlsx", "CRF_PR", "pr"),
    ("CRF_PR_RS_RadioTherapy.xlsx", "CRF_PR_RS", "pr_rs"),
    ("CRF_SC.xlsx", "CRF_SC", "sc"),
    ("CRF_SU.xlsx", "CRF_SU", "su"),
    ("CRF_VS.xlsx", "CRF_VS", "vs"),
    ("CRF_QRS_6MWT.xlsx", "CRF_QRS_6MWT", "6mwt"),
    ("CRF_QRS_ADAS_COG.xlsx", "CRF_ADAS-COG", "adas"),
    ("CRF_QRS_EQ5D-5L.xlsx", "CRF_QRS_EQ5D-5L", "eq5d"),
    ("CRF_QRS_TTS.xlsx", "CRF_QRS_TTS", "tts"),
]


def _crf_draft_jobs(out_folder):
    return [
        ManifestJob({
            "excel_file": os.path.join(WORKBOOKS_DIR, "crf", workbook),
            "range": sheet,
            "type": crf_type,
            "package": "20260731",
            "override_package_date": "2026-07-31",
            "out_folder": str(out_folder),
        })
        for workbook, sheet, crf_type in _CRF_DRAFT_SOURCES
    ]


@pytest.mark.golden
def test_bc_pasi_fredriksson_matches_published_yaml(tmp_path):
    job = _r18_job("R18_BC_PASI_FREDRIKSSON.xlsx", "BC_PASI_FREDRIKSSON", tmp_path)

    enum_index = build_enum_index(SCHEMA_PATHS)
    issue_log = IssueLog(BC_ISSUE_ID_COLUMNS)

    written = convert_bc_job(job, enum_index, _StubNCIEVS(), issue_log)

    pasi_bc_ids = ["C191040", "C190947"] + [f"C1910{n}" for n in range(66, 82)]
    golden_names = {f"bc__{bc_id.lower()}.yaml" for bc_id in pasi_bc_ids}

    generated_names = {os.path.basename(path) for path in written}
    assert generated_names == golden_names
    assert golden_names <= set(os.listdir(GOLDEN_BC_DIR))

    for name in generated_names:
        with open(os.path.join(tmp_path, name), "r", encoding="utf-8") as fh:
            generated = yaml.safe_load(fh)
        with open(os.path.join(GOLDEN_BC_DIR, name), "r", encoding="utf-8") as fh:
            golden = yaml.safe_load(fh)
        assert generated == golden, name


@pytest.mark.golden
def test_sdtm_pasi_fredriksson_matches_published_yaml(tmp_path):
    job = _r18_sdtm_job("R18_BC_PASI_FREDRIKSSON.xlsx", "SDTM_PASI_FREDRIKSSON", tmp_path)

    enum_index = build_enum_index(SCHEMA_PATHS)
    issue_log = IssueLog(SDTM_ISSUE_ID_COLUMNS)

    written = convert_sdtm_job(job, enum_index, _StubCodelistIndex(), _StubRelationsIndex(), issue_log)

    pasi_vlm_group_ids = [
        f"PASI03{region}{measure}"
        for region in ("HEAD", "TRUNK", "UPPEREX", "LOWEREX")
        for measure in ("ERYTHEMA", "THICKNESS", "SCALING", "AREASCORE")
    ]
    golden_names = {f"sdtm_{vlm_group_id.lower()}.yaml" for vlm_group_id in pasi_vlm_group_ids}

    generated_names = {os.path.basename(path) for path in written}
    assert generated_names == golden_names
    assert golden_names <= set(os.listdir(GOLDEN_SDTM_DIR))

    for name in generated_names:
        with open(os.path.join(tmp_path, name), "r", encoding="utf-8") as fh:
            generated = yaml.safe_load(fh)
        with open(os.path.join(GOLDEN_SDTM_DIR, name), "r", encoding="utf-8") as fh:
            golden = yaml.safe_load(fh)
        assert generated == golden, name


@pytest.mark.golden
def test_sdtm_brca_taug_matches_published_yaml(tmp_path):
    # This workbook's SDTM_BrCa sheet carries ~5,500 leftover hyperlinks on EMPTY cells (including a few
    # inside the real table, e.g. J120). SAS reads them as blank; the port must too, or AJCCV7_AJCC101-105
    # and RADIATIONCANCER gain dataElementConceptId/codelist values the curators never entered.
    job = _r18_sdtm_job("R18_BC_DSS_BrCa_TAUG.xlsx", "SDTM_BrCa", tmp_path)

    enum_index = build_enum_index(SCHEMA_PATHS)
    issue_log = IssueLog(SDTM_ISSUE_ID_COLUMNS)

    written = convert_sdtm_job(job, enum_index, _StubCodelistIndex(), _StubRelationsIndex(), issue_log)

    generated_names = {os.path.basename(path) for path in written}
    affected = {f"sdtm_ajccv7_ajcc10{n}.yaml" for n in range(1, 6)} | {"sdtm_radiationcancer.yaml"}
    assert affected <= generated_names
    assert generated_names <= set(os.listdir(GOLDEN_SDTM_DIR))

    for name in generated_names:
        with open(os.path.join(tmp_path, name), "r", encoding="utf-8") as fh:
            generated = yaml.safe_load(fh)
        with open(os.path.join(GOLDEN_SDTM_DIR, name), "r", encoding="utf-8") as fh:
            golden = yaml.safe_load(fh)
        assert generated == golden, name


# The published radiotherapy YAML was generated from an earlier revision of
# CRF_PR_RS_RadioTherapy.xlsx than the one committed alongside it (the workbook carries
# dec_id/sdtm_annotation values the YAML lacks, and the YAML carries significantDigits and an
# sdtmDatasetSpecializationId the workbook lacks).
_STALE_GOLDEN_CRF = {
    "crf_pr_prior_rad_therapy_yes_no_indicator.yaml",
    "crf_pr_priorradtherapy.yaml",
    "crf_pr_subsequentradtherapy.yaml",
    "crf_pr_subsequentradtherapyyesnoindicator.yaml",
    "crf_rs_radtherapyresponse.yaml",
}


@pytest.mark.golden
def test_crf_draft_matches_published_yaml(tmp_path):
    # Lower-confidence fixture (per plans/port-sas-utilities-to-python.md): the 20260731
    # CRF draft. Runs every per-domain workbook in the package.
    issue_log = IssueLog(CRF_ISSUE_ID_COLUMNS)
    written = []
    for job in _crf_draft_jobs(tmp_path):
        written.extend(convert_crf_job(job, _StubCodelistIndex(), issue_log))

    generated_names = {os.path.basename(path) for path in written}
    golden_names = set(os.listdir(GOLDEN_CRF_DIR))
    assert generated_names == golden_names

    for name in generated_names - _STALE_GOLDEN_CRF:
        with open(os.path.join(tmp_path, name), "r", encoding="utf-8") as fh:
            generated = yaml.safe_load(fh)
        with open(os.path.join(GOLDEN_CRF_DIR, name), "r", encoding="utf-8") as fh:
            golden = yaml.safe_load(fh)
        assert generated == golden, name
