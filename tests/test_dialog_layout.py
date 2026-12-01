from PyQt6.QtWidgets import QDialog

from desktop_calendar.ui.dialogs.base import fit_dialog_to_screen


def test_dialog_geometry_is_constrained_to_available_screen(qapp):
    screen = qapp.primaryScreen()
    available = screen.availableGeometry()
    dialog = QDialog()
    try:
        fit_dialog_to_screen(
            dialog,
            (available.width() * 2, available.height() * 2),
            minimum_size=(200, 150),
        )

        assert dialog.width() <= available.width() - 48
        assert dialog.height() <= available.height() - 48
        assert available.contains(dialog.frameGeometry().topLeft())
        assert available.contains(dialog.frameGeometry().bottomRight())
    finally:
        dialog.deleteLater()
