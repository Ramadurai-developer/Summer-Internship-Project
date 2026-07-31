from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
from DLMS.models import Branch, UserProfile, Book, BookInstance, Loan, Reservation, Fine

class ModelTests(TestCase):
    def setUp(self):
        # Setup Branch
        self.branch = Branch.objects.create(
            name="Test Branch",
            address="123 Test Street",
            phone="555-9999"
        )
        
        # Setup Book
        self.book = Book.objects.create(
            title="Algorithm Design",
            author="Jon Kleinberg",
            isbn="9780321295354",
            publisher="Pearson",
            publication_date=date(2005, 3, 16),
            category="Technology",
            is_ebook=False
        )
        
        # Setup BookInstance copy
        self.copy = BookInstance.objects.create(
            book=self.book,
            branch=self.branch,
            status="available"
        )
        
        # Setup Member User
        self.member_user = User.objects.create_user("testmember", "member@test.com", "pass123")
        self.member_profile = UserProfile.objects.create(
            user=self.member_user,
            role="member",
            branch=self.branch
        )
        
        # Setup Librarian User
        self.librarian_user = User.objects.create_user("testlib", "lib@test.com", "pass123")
        self.librarian_profile = UserProfile.objects.create(
            user=self.librarian_user,
            role="librarian",
            branch=self.branch
        )

    def test_copy_creation(self):
        """Assert instance copies are created with available status by default."""
        self.assertEqual(self.copy.status, "available")
        self.assertEqual(self.copy.book.title, "Algorithm Design")
        self.assertEqual(self.copy.branch.name, "Test Branch")

    def test_overdue_and_fine_calculation(self):
        """Assert that Loan overdue updates status and calculates daily fine (₹5.00/day)."""
        # Create a loan that was due 5 days ago and is not returned
        loan = Loan.objects.create(
            book_instance=self.copy,
            member=self.member_user,
            issue_date=timezone.now().date() - timedelta(days=15),
            due_date=timezone.now().date() - timedelta(days=5),
            status="issued"
        )
        
        # Check overdue flag status
        is_overdue = loan.check_overdue()
        self.assertTrue(is_overdue)
        self.assertEqual(loan.status, "overdue")
        
        # Check fine amount calculation: 5 days overdue = ₹25.00 fine
        fine_amt = loan.get_fine_amount()
        self.assertEqual(fine_amt, 25.00)
        
        # Create the Fine object
        fine = Fine.objects.create(loan=loan, amount=fine_amt, paid=False)
        self.assertFalse(fine.paid)
        self.assertEqual(fine.amount, Decimal('25.00'))


class ViewPermissionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch = Branch.objects.create(name="Test Branch", address="123 Test St", phone="555-9999")
        
        # Member Setup
        self.member_user = User.objects.create_user("testmember", "member@test.com", "pass123")
        self.member_profile = UserProfile.objects.create(user=self.member_user, role="member", branch=self.branch)
        
        # Librarian Setup
        self.librarian_user = User.objects.create_user("testlib", "lib@test.com", "pass123")
        self.librarian_profile = UserProfile.objects.create(user=self.librarian_user, role="librarian", branch=self.branch)

    def test_catalog_anonymous_access(self):
        """Assert catalog view is open to unauthenticated users."""
        response = self.client.get('/catalog/')
        self.assertEqual(response.status_code, 200)

    def test_checkout_scanner_member_denied(self):
        """Assert members are blocked from accessing checkout tools."""
        self.client.login(username="testmember", password="pass123")
        response = self.client.get('/librarian/checkout/')
        # Should redirect back to catalog/dashboard or warn
        self.assertEqual(response.status_code, 302) # Redirects due to messages.error block

    def test_checkout_scanner_librarian_allowed(self):
        """Assert librarians can access checkout tools."""
        self.client.login(username="testlib", password="pass123")
        response = self.client.get('/librarian/checkout/')
        self.assertEqual(response.status_code, 200)
