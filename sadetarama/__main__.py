"""Sade Tarama — fotoğraftan ölçekli 2B çizim (Linux masaüstü)."""
import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication
    from .ui import theme
    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Sade Tarama")
    app.setDesktopFileName("sade-tarama")
    theme.apply(app)
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1:
        w.open_path(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
