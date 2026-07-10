from scripts.check_wheel_build import REQUIRED_SUFFIXES, check_wheel_build


def test_wheel_build_includes_external_symbolic_assets() -> None:
    required = {
        "schemas/symbolic_analysis.schema.json",
        "templates/external_symbolic_discovery/program.md",
        "templates/external_symbolic_discovery/task_context.json",
        "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
    }
    assert required.issubset(REQUIRED_SUFFIXES)

    report = check_wheel_build()

    assert report["status"] == "ok", report
    assert report["missing_required_suffixes"] == []
