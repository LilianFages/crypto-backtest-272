"""Entry point: the command crypto-backtest opens the application in the browser."""

import sys
from pathlib import Path

from streamlit.web import cli

APP = Path(__file__).parent / "app" / "main.py"
OPTIONS = [
    "--server.address=localhost",  # Only this computer can open the page.
    "--server.showEmailPrompt=false",
    "--browser.gatherUsageStats=false",
    "--client.toolbarMode=minimal",
    "--global.disableWidgetStateDuplicationWarning=true",  # Harmless message in the terminal.
    "--theme.base=light",
    "--theme.primaryColor=#17324d",
    "--theme.secondaryBackgroundColor=#f5f6f8",
    "--theme.textColor=#1c2430",
    "--theme.borderColor=#e3e6ea",
]


def main() -> None:
    """Start Streamlit, as the command "streamlit run app.py" would do."""
    sys.argv = ["streamlit", "run", str(APP), *OPTIONS]
    sys.exit(cli.main())


if __name__ == "__main__":
    main()
