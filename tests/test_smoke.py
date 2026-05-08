from typer.testing import CliRunner

from local_jira_brain.cli import app


def test_help_command_runs() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Build a local AI brain from Jira tickets" in result.stdout
