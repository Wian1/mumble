import pytest

from mumble_pipeline.cli import STAGES, build_parser, main


def test_every_stage_requires_lang():
    parser = build_parser()
    for stage in STAGES:
        with pytest.raises(SystemExit):
            parser.parse_args([stage])
        assert parser.parse_args([stage, "--lang", "fr"]).lang == "fr"


def test_unimplemented_stage_exits_nonzero(capsys):
    assert main(["ingest", "--lang", "fr"]) == 2
    assert "not implemented" in capsys.readouterr().err
