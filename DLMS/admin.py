from django.contrib import admin
from .models import Book, BookInstance, Branch, UserProfile, Reservation, Loan, Fine, ReadingList, EBookPurchase


# Register your models here.
admin.site.register(Book)
admin.site.register(BookInstance)
admin.site.register(Branch)
admin.site.register(UserProfile)
admin.site.register(Reservation)
admin.site.register(Loan)
admin.site.register(Fine)
admin.site.register(ReadingList)
admin.site.register(EBookPurchase)
