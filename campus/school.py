"""Links to the services EPI runs itself, on episup.com and My EPI UP.

EPIConnect links to them and never copies their content: the calendars, for
example, are marked provisional and change during the year.
"""

SITE = 'https://www.episup.com/fr'

SCHOOLS = [
    {'name': 'EPI Digital School', 'about': 'Software, data, security, cloud and digital business',
     'url': f'{SITE}/epi-digital-school-0', 'calendar': f'{SITE}/calendrier-epi-digital-school'},
    {'name': 'EPI Polytechnique', 'about': 'Civil, electrical, industrial and mechanical engineering',
     'url': f'{SITE}/epi-polytechnique', 'calendar': f'{SITE}/calendrier-epi-polytechnique'},
    {'name': 'EPI Architecture', 'about': 'Architecture, in five years',
     'url': f'{SITE}/epi-arch', 'calendar': f'{SITE}/calendrier-epi-arch'},
    {'name': 'EPI Business School', 'about': 'Accounting, finance, marketing and management',
     'url': f'{SITE}/epi-business-school', 'calendar': f'{SITE}/calendrier-epi-business-school'},
]

SERVICES = [
    ('Studies', [
        ('My EPI UP', 'The school\'s student portal', 'https://app.myepiup.com'),
        ('Internships and projects', 'Types, validation and forms', f'{SITE}/stages'),
        ('Work-study', 'Studying in alternance with a company', f'{SITE}/alternance'),
        ('Certifications', 'Catalogue of certification courses', f'{SITE}/catalogue'),
    ]),
    ('Administration', [
        ('Registration', 'How to register', f'{SITE}/inscription'),
        ('Scholarships', 'Grants and conditions', f'{SITE}/bourses'),
        ('Internal rules', 'Rules that apply on campus', f'{SITE}/reglement-interne'),
        ('International students', 'Arriving and living in Tunisia', f'{SITE}/etudiants-internationaux'),
    ]),
    ('Campus', [
        ('News', 'Announcements from the school', f'{SITE}/actualites'),
        ('Partner universities', 'Studying abroad', f'{SITE}/universites-internationales-partenaires'),
        ('Questions and answers', 'The school\'s own FAQ', f'{SITE}/faq'),
        ('Contact', 'Reach the administration', f'{SITE}/contact'),
    ]),
]
