"""--match-video-name (owner W630): name the translation after the video.

The GUI's AI SRT Translate tab checkbox sends `--match-video-name` through
api.py to whisperjav.translate.cli. The naming logic lives in
translate/output_naming.py so it is testable without cli.py's argument
parser (cli.py exits at import when the translate extra is absent).

call-chain (source assertions): GUI checkbox → app.js collectOptions
match_video_name → api.py --match-video-name → cli.py flag → output_naming.
"""
import re
from pathlib import Path

from whisperjav.translate.output_naming import (
    generate_video_output_path,
    move_same_video_subtitles,
    same_video_subtitle_files,
    video_stem,
)


class TestVideoStem:
    def test_merged_whisperjav(self):
        assert video_stem("SONE-853.ja.merged.whisperjav") == "SONE-853"

    def test_pass_tag(self):
        assert video_stem("SONE-853.ja.pass1") == "SONE-853"
        assert video_stem("SONE-853.ja.pass2") == "SONE-853"

    def test_single_pass_whisperjav(self):
        assert video_stem("SONE-853.ja.whisperjav") == "SONE-853"

    def test_language_only(self):
        assert video_stem("SONE-853.ja") == "SONE-853"

    def test_dotted_video_name_keeps_its_dot_part(self):
        # v2 is part of the video's own name, not a language
        assert video_stem("SONE-853.v2.ja.pass1") == "SONE-853.v2"

    def test_no_language_to_strip(self):
        assert video_stem("SONE-853") == "SONE-853"

    def test_short_language_code_chinese_audio(self):
        # Chinese-audio run: the transcription side writes the ASR config's short
        # code (ensemble/utils.py resolve_language_code), e.g. zh
        assert video_stem("SONE-853.zh.merged.whisperjav") == "SONE-853"
        assert video_stem("SONE-853.zh.pass1") == "SONE-853"
        assert video_stem("SONE-853.zh") == "SONE-853"

    def test_three_letter_code(self):
        assert video_stem("SONE-853.kor.pass2") == "SONE-853"


class TestGenerateVideoOutputPath:
    def test_beside_input(self, tmp_path):
        src = tmp_path / "SONE-853.ja.merged.whisperjav.srt"
        assert generate_video_output_path(src) == str(tmp_path / "SONE-853.srt")


class TestSameVideoSubtitleFiles:
    def test_two_pass_family(self, tmp_path):
        files = [
            "SONE-853.ja.pass1.srt",
            "SONE-853.ja.pass2.srt",
            "SONE-853.ja.merged.whisperjav.srt",
            "SONE-853.ja.srt",
        ]
        for name in files:
            (tmp_path / name).write_text("1\n", encoding="utf-8")
        # Not the same video's raw material:
        (tmp_path / "SONE-853.srt").write_text("", encoding="utf-8")          # the translation itself
        (tmp_path / "SONE-853.v2.srt").write_text("", encoding="utf-8")       # title carries a dot, not a language
        (tmp_path / "SONE-854.ja.pass1.srt").write_text("", encoding="utf-8") # another video
        (tmp_path / "notes.txt").write_text("", encoding="utf-8")

        found = same_video_subtitle_files(tmp_path, tmp_path / "SONE-853.ja.merged.whisperjav.srt")
        assert [p.name for p in found] == sorted(files)

    def test_chinese_audio_short_code_family(self, tmp_path):
        # a zh (Chinese-audio) run: same behavior as ja
        files = ["SONE-853.zh.pass1.srt", "SONE-853.zh.pass2.srt",
                 "SONE-853.zh.merged.whisperjav.srt"]
        for name in files:
            (tmp_path / name).write_text("", encoding="utf-8")
        found = same_video_subtitle_files(tmp_path, tmp_path / "SONE-853.zh.merged.whisperjav.srt")
        assert [p.name for p in found] == sorted(files)
        assert generate_video_output_path(tmp_path / "SONE-853.zh.merged.whisperjav.srt") \
            == str(tmp_path / "SONE-853.srt")

    def test_target_language_sibling_included(self, tmp_path):
        # an earlier run's SONE-853.chinese.srt also steps aside (strict口径: language-suffixed)
        (tmp_path / "SONE-853.chinese.srt").write_text("", encoding="utf-8")
        (tmp_path / "SONE-853.ja.merged.whisperjav.srt").write_text("", encoding="utf-8")
        found = same_video_subtitle_files(tmp_path, tmp_path / "SONE-853.ja.merged.whisperjav.srt")
        assert [p.name for p in found] == ["SONE-853.chinese.srt", "SONE-853.ja.merged.whisperjav.srt"]


class TestMoveSameVideoSubtitles:
    def test_moves_family_and_subtrans_into_raw_subs(self, tmp_path):
        moved_names = []
        for name in ("SONE-853.ja.pass1.srt", "SONE-853.ja.pass2.srt",
                     "SONE-853.ja.merged.whisperjav.srt"):
            (tmp_path / name).write_text("x", encoding="utf-8")
            moved_names.append(name)
        # project state travels with its srt
        (tmp_path / "SONE-853.ja.pass1.srt.subtrans").write_text("{}", encoding="utf-8")
        # the video-named translation stays beside the video
        out = tmp_path / "SONE-853.srt"
        out.write_text("translation", encoding="utf-8")

        result = move_same_video_subtitles(tmp_path / "SONE-853.ja.merged.whisperjav.srt")

        expected = sorted(moved_names + ["SONE-853.ja.pass1.srt.subtrans"])
        assert sorted(result) == expected
        raw = tmp_path / "raw_subs"
        assert sorted(p.name for p in raw.glob("*")) == expected
        assert out.exists()
        assert out.read_text(encoding="utf-8") == "translation"
        for name in moved_names:
            assert not (tmp_path / name).exists()

    def test_replaces_stale_copy_in_raw_subs(self, tmp_path):
        src = tmp_path / "SONE-853.ja.merged.whisperjav.srt"
        src.write_text("new", encoding="utf-8")
        raw = tmp_path / "raw_subs"
        raw.mkdir()
        stale = raw / "SONE-853.ja.merged.whisperjav.srt"
        stale.write_text("old", encoding="utf-8")

        move_same_video_subtitles(src)

        assert stale.read_text(encoding="utf-8") == "new"
        assert not src.exists()

    def test_no_family_creates_no_folder(self, tmp_path):
        # a plain <name>.srt (no language tag) has no same-video family at all
        (tmp_path / "notes.srt").write_text("", encoding="utf-8")
        result = move_same_video_subtitles(tmp_path / "notes.srt")
        assert result == []
        assert not (tmp_path / "raw_subs").exists()

    def test_plain_language_tagged_input_is_its_own_family(self, tmp_path):
        # strict owner口径: <name>.<lang>.srt counts as same-video material, so even a
        # non-whisperjav language-tagged source steps aside into raw_subs
        src = tmp_path / "SONE-853.ja.srt"
        src.write_text("raw", encoding="utf-8")
        result = move_same_video_subtitles(src)
        assert result == ["SONE-853.ja.srt"]
        assert (tmp_path / "raw_subs" / "SONE-853.ja.srt").exists()
        assert not src.exists()


class TestServiceMatchVideoName:
    """The Ensemble tab's --translate hook (service.py translate_with_config).
    All external work (instruction fetch, model listing, the translation itself)
    is monkeypatched away; only the naming/moving behavior is under test."""

    def _run(self, monkeypatch, tmp_path, *, match_video_name, provider="deepseek"):
        import whisperjav.translate.service as service

        # the ensemble hook receives the merged output of a run
        src = tmp_path / "SONE-853.ja.merged.whisperjav.srt"
        src.write_text("1\n", encoding="utf-8")
        (tmp_path / "SONE-853.ja.pass1.srt").write_text("", encoding="utf-8")

        written = {}

        def fake_translate(input_path, output_path, **kwargs):
            written["output"] = Path(output_path)
            Path(output_path).write_text("translation", encoding="utf-8")
            return str(output_path)

        monkeypatch.setattr(service, "translate_subtitle", fake_translate)
        monkeypatch.setattr(service, "_resolve_instruction_file", lambda *a, **k: None)
        monkeypatch.setattr(service, "load_settings", lambda *a, **k: {})
        monkeypatch.setattr(service, "_resolve_api_key", lambda *a, **k: "test-key")
        monkeypatch.setattr(service, "_resolve_model", lambda *a, **k: "test-model")
        import whisperjav.translate.providers as providers
        monkeypatch.setattr(providers, "missing_model_line_once", lambda *a, **k: None)

        result = service.translate_with_config(
            input_path=str(src),
            provider=provider,
            target_lang="chinese",
            api_key="test-key",
            match_video_name=match_video_name,
        )
        return result, written["output"]

    def test_flag_names_after_video_and_moves_family(self, monkeypatch, tmp_path):
        result, out = self._run(monkeypatch, tmp_path, match_video_name=True)
        assert out == tmp_path / "SONE-853.srt"
        assert result == out
        assert out.read_text(encoding="utf-8") == "translation"
        # the pass/merged raw material stepped aside
        raw = tmp_path / "raw_subs"
        assert sorted(p.name for p in raw.glob("*.srt")) == [
            "SONE-853.ja.merged.whisperjav.srt", "SONE-853.ja.pass1.srt"]

    def test_default_keeps_language_suffix_and_files(self, monkeypatch, tmp_path):
        result, out = self._run(monkeypatch, tmp_path, match_video_name=False)
        # legacy naming: strip_language_suffix sees "whisperjav" at the end, not a
        # language, so the merged tags stay in the name
        assert out == tmp_path / "SONE-853.ja.merged.whisperjav.chinese.srt"
        # nothing moved: the family stays where it was
        assert (tmp_path / "SONE-853.ja.pass1.srt").exists()
        assert not (tmp_path / "raw_subs").exists()

    def test_explicit_output_path_wins(self, monkeypatch, tmp_path):
        import whisperjav.translate.service as service

        def fake_translate(input_path, output_path, **kwargs):
            Path(output_path).write_text("t", encoding="utf-8")
            return str(output_path)

        monkeypatch.setattr(service, "translate_subtitle", fake_translate)
        monkeypatch.setattr(service, "_resolve_instruction_file", lambda *a, **k: None)
        monkeypatch.setattr(service, "load_settings", lambda *a, **k: {})
        monkeypatch.setattr(service, "_resolve_api_key", lambda *a, **k: "k")
        monkeypatch.setattr(service, "_resolve_model", lambda *a, **k: "m")
        import whisperjav.translate.providers as providers
        monkeypatch.setattr(providers, "missing_model_line_once", lambda *a, **k: None)

        src = tmp_path / "SONE-853.ja.merged.whisperjav.srt"
        src.write_text("1", encoding="utf-8")
        out = service.translate_with_config(
            input_path=str(src), provider="deepseek", target_lang="chinese",
            api_key="k", match_video_name=True,
            output_path=str(tmp_path / "explicit.srt"))
        assert out == tmp_path / "explicit.srt"
        assert (tmp_path / "explicit.srt").read_text(encoding="utf-8") == "t"


class TestCallChain:
    """Source-level verification (cli.py cannot be imported: its dependency
    check exits when the translate extra is absent)."""

    def test_cli_registers_flag(self):
        cli = Path("whisperjav/translate/cli.py").read_text(encoding="utf-8")
        assert re.search(r"add_argument\(\s*'--match-video-name'", cli)
        # the flag actually steers output naming and the raw_subs move
        assert "generate_video_output_path" in cli
        assert "move_same_video_subtitles" in cli

    def test_api_passes_flag(self):
        api = Path("whisperjav/webview_gui/api.py").read_text(encoding="utf-8")
        assert "'match_video_name'" in api and '"--match-video-name"' in api

    def test_gui_checkbox_and_options(self):
        html = Path("whisperjav/webview_gui/assets/index.html").read_text(encoding="utf-8")
        assert 'id="translatorMatchVideoName"' in html
        app = Path("whisperjav/webview_gui/assets/app.js").read_text(encoding="utf-8")
        assert "translatorMatchVideoName" in app and "match_video_name" in app

    def test_main_registers_translate_flag_and_passes_it(self):
        main = Path("whisperjav/main.py").read_text(encoding="utf-8")
        assert '"--translate-match-video-name"' in main
        # every translate_with_config call site forwards the flag
        assert main.count("match_video_name=getattr(args, 'translate_match_video_name'") == 3

    def test_service_implements_flag(self):
        service = Path("whisperjav/translate/service.py").read_text(encoding="utf-8")
        assert "match_video_name: bool = False" in service
        assert "generate_video_output_path" in service
        assert "move_same_video_subtitles" in service

    def test_ensemble_gui_chain_and_linked_checkboxes(self):
        # Ensemble tab checkbox -> collectConfig match_video_name -> api flag
        html = Path("whisperjav/webview_gui/assets/index.html").read_text(encoding="utf-8")
        assert 'id="ensembleMatchVideoName"' in html
        app = Path("whisperjav/webview_gui/assets/app.js").read_text(encoding="utf-8")
        assert "bindMatchVideoNameLink" in app
        # the link syncs both ids...
        assert "ensembleMatchVideoName" in app and "translatorMatchVideoName" in app
        # ...and the ensemble config carries the setting
        assert "config.match_video_name" in app
        api = Path("whisperjav/webview_gui/api.py").read_text(encoding="utf-8")
        assert '"--translate-match-video-name"' in api

    def test_ensemble_vtt_gates_the_checkbox(self):
        # a non-SRT output format force-unchecks and disables the Ensemble copy,
        # and the flag is not sent (the VTT conversion runs after the raw_subs move)
        app = Path("whisperjav/webview_gui/assets/app.js").read_text(encoding="utf-8")
        assert "applyFormatGate" in app
        assert "ensembleBox.disabled = !srt" in app
        assert "'srt')" in app and "outputFormat" in app
        api = Path("whisperjav/webview_gui/api.py").read_text(encoding="utf-8")
        assert re.search(
            r"match_video_name['\"],\s*False\)\s*and\s*output_format == 'srt'", api) or \
            "and output_format == 'srt'" in api
