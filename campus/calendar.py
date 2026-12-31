"""One event as an iCalendar file (RFC 5545), for "Add to calendar"."""
from datetime import timedelta, timezone as tz

STAMP = '%Y%m%dT%H%M%SZ'


def _text(value):
    value = value.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,')
    return value.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\\n')


def _fold(line):
    """Lines are limited to 75 octets; continuation lines start with a space."""
    parts, current, size = [], '', 0
    for char in line:
        width = len(char.encode())
        if size + width > 74:
            parts.append(current)
            current, size = '', 0
        current += char
        size += width
    return '\r\n '.join([*parts, current])


def event_to_ics(event, url, host):
    def stamp(moment):
        return moment.astimezone(tz.utc).strftime(STAMP)

    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//EPIConnect//Events//EN',
        'BEGIN:VEVENT',
        f'UID:event-{event.pk}@{host}',
        f'DTSTAMP:{stamp(event.updated_at)}',
        f'DTSTART:{stamp(event.starts_at)}',
        f'DTEND:{stamp(event.ends_at or event.starts_at + timedelta(hours=1))}',
        f'SUMMARY:{_text(event.title)}',
        f'LOCATION:{_text(event.location)}',
        f'DESCRIPTION:{_text(event.description)}',
        f'URL:{url}',
        'END:VEVENT',
        'END:VCALENDAR',
    ]
    return '\r\n'.join(_fold(line) for line in lines) + '\r\n'
