from datetime import timedelta

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from auditlog.models import AuditLog
from campus.models import Club, Event
from core.testutils import make_user
from notifications.models import Notification


def in_days(days, **extra):
    return timezone.now() + timedelta(days=days, **extra)


def make_event(title='Tournament', days=5, **extra):
    return Event.objects.create(
        title=title, description='d', location='Hall', starts_at=in_days(days), **extra)


class AttendanceTests(TestCase):
    def setUp(self):
        self.student = make_user('student')
        self.client.force_login(self.student)

    def attend(self, event, going='true'):
        return self.client.post(reverse('campus:attend', args=[event.pk]), {'going': going})

    def test_take_and_give_back_a_place(self):
        event = make_event()
        self.attend(event)
        self.attend(event)  # repeating the request changes nothing
        self.assertEqual(list(event.attendees.all()), [self.student])
        self.attend(event, going='false')
        self.assertFalse(event.attendees.exists())

    def test_capacity_is_respected(self):
        event = make_event(capacity=1)
        event.attendances.create(user=make_user('first'))
        self.attend(event)
        self.assertEqual(event.attendees.count(), 1)
        self.assertContains(self.client.get(reverse('campus:event', args=[event.pk])), 'Every place is taken')

    def test_past_event_is_closed(self):
        event = make_event(days=-2)
        self.attend(event)
        self.assertFalse(event.attendees.exists())

    def test_unverified_student_cannot_attend(self):
        event = make_event()
        self.client.force_login(make_user('new', verified=False))
        self.assertEqual(self.attend(event).status_code, 403)

    def test_attendee_names_are_hidden_from_visitors(self):
        event = make_event()
        event.attendances.create(user=self.student)
        url = reverse('campus:event', args=[event.pk])
        profile = reverse('users:profile', args=[self.student.pk])
        self.assertContains(self.client.get(url), 'Who is going')
        self.client.logout()
        response = self.client.get(url)
        self.assertNotContains(response, 'Who is going')
        self.assertNotContains(response, profile)


class EventListTests(TestCase):
    def test_upcoming_and_past_are_separate(self):
        make_event('Future match')
        make_event('Old match', days=-3)
        running = make_event('Running now', days=-1)
        Event.objects.filter(pk=running.pk).update(ends_at=in_days(1))
        upcoming = self.client.get(reverse('campus:events'))
        self.assertEqual([e.title for e in upcoming.context['events']], ['Running now', 'Future match'])
        past = self.client.get(reverse('campus:events'), {'show': 'past'})
        self.assertEqual([e.title for e in past.context['events']], ['Old match'])

    def test_calendar_file(self):
        event = make_event('Talk; part 1, intro')
        response = self.client.get(reverse('campus:event_ics', args=[event.pk]))
        self.assertEqual(response['Content-Type'], 'text/calendar; charset=utf-8')
        body = response.content.decode()
        self.assertIn('SUMMARY:Talk\\; part 1\\, intro\r\n', body)
        self.assertIn(f'DTSTART:{event.starts_at:%Y%m%dT%H%M%SZ}', body)
        self.assertTrue(all(len(line.encode()) <= 75 for line in body.split('\r\n')))


class EventPublishingTests(TestCase):
    def setUp(self):
        self.lead = make_user('lead')
        self.member = make_user('member')
        self.club = Club.objects.create(name='Sport Club', description='d', lead=self.lead)
        self.club.memberships.create(user=self.member)
        self.other_club = Club.objects.create(name='Other Club', description='d')

    def publish(self, user, **overrides):
        self.client.force_login(user)
        start = timezone.localtime(in_days(3))
        data = {'title': 'Match', 'kind': 'sport', 'club': self.club.pk, 'location': 'Stadium',
                'description': 'Bring shoes', 'starts_at': start.strftime('%Y-%m-%dT%H:%M'), **overrides}
        return self.client.post(reverse('campus:event_create'), data)

    def test_lead_publishes_and_members_are_notified(self):
        self.publish(self.lead)
        event = Event.objects.get()
        self.assertEqual((event.club, event.created_by), (self.club, self.lead))
        self.assertEqual(Notification.objects.get().user, self.member)
        self.assertTrue(AuditLog.objects.filter(action='event_create', user=self.lead).exists())

    def test_lead_cannot_publish_for_another_club_or_for_the_school(self):
        for club in (self.other_club.pk, ''):
            with self.subTest(club=club):
                self.assertEqual(self.publish(self.lead, club=club).status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_student_without_a_club_cannot_publish(self):
        self.assertEqual(self.publish(self.member).status_code, 403)

    def test_lead_loses_the_right_with_the_verification(self):
        self.lead.profile.is_verified = False
        self.lead.profile.save()
        self.assertEqual(self.publish(self.lead).status_code, 403)

    def test_staff_with_permission_publishes_for_the_school(self):
        staff = make_user('staff', is_staff=True, verified=False)
        staff.user_permissions.add(Permission.objects.get(codename='add_event'))
        self.assertEqual(self.publish(staff, club='').status_code, 302)
        self.assertIsNone(Event.objects.get().club)

    def test_dates_are_validated(self):
        yesterday = timezone.localtime(in_days(-1)).strftime('%Y-%m-%dT%H:%M')
        self.assertContains(self.publish(self.lead, starts_at=yesterday), 'Choose a time in the future')
        self.assertContains(self.publish(self.lead, ends_at=yesterday), 'The end must be after the start')

    def test_changing_the_place_and_cancelling_notify_attendees(self):
        event = make_event(club=self.club)
        event.attendances.create(user=self.member)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('campus:event_edit', args=[event.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('campus:event_delete', args=[event.pk])).status_code, 403)

        self.client.force_login(self.lead)
        self.client.post(reverse('campus:event_edit', args=[event.pk]), {
            'title': event.title, 'kind': 'other', 'club': self.club.pk, 'location': 'Room 2', 'description': 'd',
            'starts_at': timezone.localtime(event.starts_at).strftime('%Y-%m-%dT%H:%M')})
        self.assertTrue(Notification.objects.filter(user=self.member, content__contains='has changed').exists())
        self.client.post(reverse('campus:event_delete', args=[event.pk]))
        self.assertFalse(Event.objects.exists())
        self.assertTrue(Notification.objects.filter(user=self.member, content__contains='cancelled').exists())


class ClubTests(TestCase):
    def setUp(self):
        self.lead = make_user('lead')
        self.club = Club.objects.create(name='AI Club', description='d', lead=self.lead)

    def membership(self, member):
        return self.client.post(reverse('campus:membership', args=[self.club.pk]), {'member': member})

    def test_join_and_leave(self):
        student = make_user('student')
        self.client.force_login(student)
        self.membership('true')
        self.membership('true')
        self.assertEqual(self.club.members.count(), 1)
        self.membership('false')
        self.assertFalse(self.club.members.exists())

    def test_lead_cannot_leave(self):
        self.client.force_login(self.lead)
        self.membership('true')
        self.membership('false')
        self.assertTrue(self.club.members.filter(pk=self.lead.pk).exists())

    def test_only_administrators_create_clubs_and_name_leads(self):
        data = {'name': 'New Club', 'field': 'sport', 'description': 'd', 'lead': 'lead'}
        self.client.force_login(self.lead)
        self.assertEqual(self.client.post(reverse('campus:club_create'), data).status_code, 403)
        # A lead edits the text, but a submitted lead is ignored.
        make_user('friend')
        self.client.post(reverse('campus:club_edit', args=[self.club.pk]),
                         {'name': 'AI Club', 'field': 'technology', 'description': 'new', 'lead': 'friend'})
        self.club.refresh_from_db()
        self.assertEqual((self.club.description, self.club.lead), ('new', self.lead))

        self.client.force_login(make_user('admin', is_superuser=True, is_staff=True))
        self.client.post(reverse('campus:club_create'), data)
        self.assertTrue(Club.objects.get(name='New Club').members.filter(pk=self.lead.pk).exists())

    def test_lead_must_be_verified(self):
        make_user('new', verified=False)
        self.client.force_login(make_user('admin', is_superuser=True, is_staff=True))
        response = self.client.post(reverse('campus:club_edit', args=[self.club.pk]),
                                    {'name': 'AI Club', 'field': 'technology', 'description': 'd', 'lead': 'new'})
        self.assertContains(response, 'No verified student has this username')
