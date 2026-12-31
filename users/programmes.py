"""Programmes taught at EPI, grouped by school, as listed on episup.com.

The grouping doubles as the <optgroup> structure of the profile form.
"""

PROGRAMME_CHOICES = [
    ('EPI Digital School', [
        ('ds-prep-tic', 'Preparatory cycle, TIC'),
        ('ds-lic-management-it', 'Licence, Business Computing'),
        ('ds-lic-software', 'Licence, Software Engineering'),
        ('ds-lic-bi', 'Licence, Business Intelligence'),
        ('ds-lic-big-data', 'Licence, Big Data'),
        ('ds-eng-software', 'Engineering, Software'),
        ('ds-eng-security', 'Engineering, Cybersecurity'),
        ('ds-eng-ai', 'Engineering, Artificial Intelligence'),
        ('ds-eng-iot', 'Engineering, IoT and Robotics'),
        ('ds-eng-vr', 'Engineering, VR and Game'),
        ('ds-eng-cloud', 'Engineering, Cloud and Networks'),
        ('ds-mas-emanagement', 'Master, E-Management'),
        ('ds-mas-marketing', 'Master, Digital Marketing'),
    ]),
    ('EPI Polytechnique', [
        ('poly-prep-iccs', 'Preparatory cycle, ICCS'),
        ('poly-lic-mechatronics', 'Licence, Mechatronics'),
        ('poly-lic-iot', 'Licence, IoT'),
        ('poly-eng-civil', 'Engineering, Civil'),
        ('poly-eng-electrical', 'Engineering, Electrical'),
        ('poly-eng-electromechanical', 'Engineering, Electromechanical'),
        ('poly-eng-industrial', 'Engineering, Industrial'),
        ('poly-eng-mechanical', 'Engineering, Mechanical'),
    ]),
    ('EPI Architecture', [
        ('arch', 'Architecture'),
    ]),
    ('EPI Business School', [
        ('bs-lic-accounting', 'Licence, Accounting'),
        ('bs-lic-marketing', 'Licence, Marketing'),
        ('bs-lic-finance', 'Licence, Finance'),
        ('bs-lic-management', 'Licence, Management'),
        ('bs-mas-cca', 'Master, CCA'),
        ('bs-mas-marketing', 'Master, Marketing'),
        ('bs-mas-projects', 'Master, Entrepreneurship and Project Management'),
        ('bs-mas-finance', 'Master, Financial Engineering'),
    ]),
]

_SCHOOL = {code: school for school, programmes in PROGRAMME_CHOICES for code, _ in programmes}


def school_of(programme):
    return _SCHOOL.get(programme, '')
