"""Low-priority report rendering isolated from online algorithm requests."""
import os


def initialize_report_worker():
    """Keep document rendering below interactive solver work when CPU is busy."""
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass


def render_report(title, payload, file_format):
    from .reports import export_report

    return str(export_report(title, payload, file_format))
