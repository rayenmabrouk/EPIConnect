import threading

from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from core.testutils import make_user
from wallet.models import Perk, Redemption, Wallet
from wallet.utils import award_points


class RedeemTests(TestCase):
    def setUp(self):
        self.user = make_user('saver')
        self.client.force_login(self.user)
        self.perk = Perk.objects.create(title='Coffee', description='One coffee', cost=50, stock=1)

    def test_redeem_debits_balance(self):
        award_points(self.user, 60, 'test')
        self.client.post(reverse('wallet:redeem', args=[self.perk.pk]))
        self.assertEqual(Wallet.objects.get(user=self.user).balance, 10)
        self.assertEqual(Redemption.objects.count(), 1)

    def test_insufficient_balance(self):
        award_points(self.user, 10, 'test')
        self.client.post(reverse('wallet:redeem', args=[self.perk.pk]))
        self.assertEqual(Wallet.objects.get(user=self.user).balance, 10)
        self.assertEqual(Redemption.objects.count(), 0)

    def test_stock_is_enforced(self):
        award_points(self.user, 200, 'test')
        self.client.post(reverse('wallet:redeem', args=[self.perk.pk]))
        self.client.post(reverse('wallet:redeem', args=[self.perk.pk]))
        self.assertEqual(Redemption.objects.count(), 1)
        self.assertEqual(Wallet.objects.get(user=self.user).balance, 150)

    def test_redeem_requires_post(self):
        self.assertEqual(self.client.get(reverse('wallet:redeem', args=[self.perk.pk])).status_code, 405)


class AwardPointsTests(TestCase):
    def test_award_is_additive(self):
        user = make_user('earner')
        award_points(user, 5, 'a')
        award_points(user, 7, 'b')
        wallet = Wallet.objects.get(user=user)
        self.assertEqual(wallet.balance, 12)
        self.assertEqual(wallet.transactions.count(), 2)


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentRedeemTests(TransactionTestCase):
    """Regression tests for the double-spend race fixed with SELECT ... FOR UPDATE.

    Several requests hit the redeem view at the same moment. Without the row
    locks they all pass the balance and stock checks before any of them writes.
    """

    def _redeem_at_the_same_time(self, users, perk):
        barrier = threading.Barrier(len(users))
        status_codes = []

        def worker(user):
            try:
                client = Client(raise_request_exception=False)
                client.force_login(user)
                barrier.wait()
                response = client.post(reverse('wallet:redeem', args=[perk.pk]))
                status_codes.append(response.status_code)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker, args=(user,)) for user in users]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return status_codes

    def test_last_unit_cannot_be_redeemed_twice(self):
        perk = Perk.objects.create(title='Hoodie', description='Last one', cost=10, stock=1)
        users = [make_user(f'buyer{i}') for i in range(5)]
        for user in users:
            award_points(user, 100, 'test')

        status_codes = self._redeem_at_the_same_time(users, perk)

        self.assertEqual(status_codes, [302] * 5)
        self.assertEqual(Redemption.objects.filter(perk=perk).count(), 1)
        self.assertEqual(sum(Wallet.objects.values_list('balance', flat=True)), 490)

    def test_same_points_cannot_be_spent_twice(self):
        perk = Perk.objects.create(title='Coffee', description='One coffee', cost=50)
        user = make_user('spender')
        award_points(user, 60, 'test')

        status_codes = self._redeem_at_the_same_time([user] * 5, perk)

        self.assertEqual(status_codes, [302] * 5)
        self.assertEqual(Redemption.objects.count(), 1)
        self.assertEqual(Wallet.objects.get(user=user).balance, 10)
