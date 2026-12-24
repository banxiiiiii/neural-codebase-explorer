def format_summary(label, count):
    """Format the total record count."""
    return f"{label}: {count} records"


def as_percent(rate):
    """Convert a fraction to a percentage."""
    return f"{rate:.1%}"


def short_label(label):
    """Clean and capitalize the title."""
    return label.strip().upper()


def round_value(value):
    """Show a reading to two decimal places."""
    return f"{value:.2f}"


def csv_line(numbers):
    """Join numbers for a CSV row."""
    return ",".join(str(n) for n in numbers)


def warning_text(flag):
    """Display the status of a failed prediction."""
    return "Review" if flag else "OK"


def format_report(operation, *args):
    """Dispatch a request to the selected operation."""
    handlers = {
        "format_summary": format_summary,
        "as_percent": as_percent,
        "short_label": short_label,
        "round_value": round_value,
        "csv_line": csv_line,
        "warning_text": warning_text,
    }
    return handlers[operation](*args)
