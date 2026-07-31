import uuid
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta

class Branch(models.Model):
    name = models.CharField(max_length=100)
    address = models.TextField()
    phone = models.CharField(max_length=20)

    class Meta:
        verbose_name_plural = "Branches"

    def __str__(self):
        return self.name

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('member', 'Member'),
        ('librarian', 'Librarian'),
        ('admin', 'Admin'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='members')
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    stripe_customer_id = models.CharField(max_length=100, blank=True, null=True)
    payment_method_saved = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

class Book(models.Model):
    title = models.CharField(max_length=250)
    author = models.CharField(max_length=200)
    isbn = models.CharField(max_length=20, unique=True)
    publisher = models.CharField(max_length=200, blank=True)
    publication_date = models.DateField(null=True, blank=True)
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='covers/', blank=True, null=True)
    is_ebook = models.BooleanField(default=False)
    ebook_file = models.FileField(upload_to='ebooks/', blank=True, null=True)
    ebook_price = models.DecimalField(max_digits=6, decimal_places=2, default=0.00)

    def __str__(self):
        return self.title

class BookInstance(models.Model):
    STATUS_CHOICES = [
        ('available', 'Available'),
        ('borrowed', 'Borrowed'),
        ('reserved', 'Reserved'),
        ('maintenance', 'Maintenance'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='instances')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='instances')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')

    def __str__(self):
        return f"{self.book.title} (Copy: {str(self.id)[:8]}) at {self.branch.name}"

class Loan(models.Model):
    STATUS_CHOICES = [
        ('issued', 'Issued'),
        ('returned', 'Returned'),
        ('overdue', 'Overdue'),
    ]
    book_instance = models.ForeignKey(BookInstance, on_delete=models.CASCADE, related_name='loans')
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name='loans')
    issue_date = models.DateField(auto_now_add=True)
    due_date = models.DateField()
    return_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='issued')

    def __str__(self):
        return f"{self.book_instance.book.title} borrowed by {self.member.username}"

    def check_overdue(self):
        """Checks if the loan is overdue and updates status if needed."""
        if self.status == 'issued' and timezone.now().date() > self.due_date:
            self.status = 'overdue'
            self.save(update_fields=['status'])
            return True
        return self.status == 'overdue'

    def get_fine_amount(self):
        """Calculates fine: ₹5.00 per day overdue."""
        if self.status == 'returned' and self.return_date and self.return_date > self.due_date:
            days = (self.return_date - self.due_date).days
            return days * 5.00
        elif self.status == 'overdue' or (self.status == 'issued' and timezone.now().date() > self.due_date):
            days = (timezone.now().date() - self.due_date).days
            return days * 5.00
        return 0.00

class Reservation(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('fulfilled', 'Fulfilled'),
        ('cancelled', 'Cancelled'),
    ]
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='reservations')
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservations')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='reservations')
    reservation_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    def __str__(self):
        return f"{self.book.title} reserved by {self.member.username} at {self.branch.name}"

class Fine(models.Model):
    loan = models.OneToOneField(Loan, on_delete=models.CASCADE, related_name='fine')
    amount = models.DecimalField(max_digits=6, decimal_places=2, default=0.00)
    paid = models.BooleanField(default=False)
    payment_date = models.DateTimeField(null=True, blank=True)
    transaction_id = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return f"Fine: ${self.amount} for {self.loan.book_instance.book.title} (Paid: {self.paid})"

class ReadingList(models.Model):
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reading_lists')
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    books = models.ManyToManyField(Book, related_name='reading_lists')
    is_public = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.name} by {self.member.username}"

class EBookPurchase(models.Model):
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name='purchases')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='purchases')
    purchase_date = models.DateTimeField(auto_now_add=True)
    amount_paid = models.DecimalField(max_digits=6, decimal_places=2)
    transaction_id = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.book.title} purchased by {self.member.username}"
