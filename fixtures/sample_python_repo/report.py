def format_summary(label, count):
    """Format the record count for a report."""
    return f"{label}: {count} records"


class Report:
    @staticmethod
    def heading(title):
        return title.strip().upper()
