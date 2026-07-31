import uuid
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.utils import timezone
from datetime import timedelta, date
from DLMS.models import Branch, UserProfile, Book, BookInstance, Loan, Reservation, Fine

class Command(BaseCommand):
    help = "Pre-populate the database with scholarly library branches, sample books, users, and transactions."

    def handle(self, *args, **options):
        self.stdout.write("Seeding database...")

        # 1. Create Branches
        b_central, _ = Branch.objects.get_or_create(
            name="Central Library",
            defaults={"address": "123 Scholarly Way, Oxford City", "phone": "555-0100"}
        )
        b_west, _ = Branch.objects.get_or_create(
            name="West End Branch",
            defaults={"address": "456 Sunset Boulevard, Westside", "phone": "555-0200"}
        )
        b_tech, _ = Branch.objects.get_or_create(
            name="Northside Tech Hub",
            defaults={"address": "789 Innovation Drive, Tech Valley", "phone": "555-0300"}
        )
        self.stdout.write("- Created branches.")

        # 2. Create Users
        # Admin / Superuser
        if not User.objects.filter(username="admin").exists():
            admin_user = User.objects.create_superuser("admin", "admin@library.com", "adminpass")
            UserProfile.objects.get_or_create(
                user=admin_user,
                defaults={"role": "admin", "branch": b_central, "phone": "555-9000", "address": "Admin Quarters"}
            )
            self.stdout.write("- Created Admin user (admin / adminpass).")
        
        # Librarian
        if not User.objects.filter(username="librarian").exists():
            lib_user = User.objects.create_user("librarian", "lib@library.com", "libpass")
            UserProfile.objects.get_or_create(
                user=lib_user,
                defaults={"role": "librarian", "branch": b_central, "phone": "555-9001", "address": "Librarian Desk"}
            )
            self.stdout.write("- Created Librarian user (librarian / libpass).")

        # Member
        member_user, _ = User.objects.get_or_create(username="member", defaults={"email": "member@gmail.com"})
        if member_user.email == "member@gmail.com":
            member_user.set_password("mempass")
            member_user.save()
        UserProfile.objects.get_or_create(
            user=member_user,
            defaults={
                "role": "member", 
                "branch": b_central, 
                "phone": "555-8001", 
                "address": "777 Quiet Street, Reading Town",
                "stripe_customer_id": "cus_mock123",
                "payment_method_saved": True
            }
        )
        self.stdout.write("- Created Member user (member / mempass).")

        # 3. Create Sample Books
        books_data = [
            {
                "title": "A Brief History of Time",
                "author": "Stephen Hawking",
                "isbn": "9780553380163",
                "publisher": "Bantam Books",
                "publication_date": date(1998, 9, 1),
                "category": "Science",
                "description": "Stephen Hawking explains the complex laws of physics and the universe in terms that anyone can understand.",
                "is_ebook": True,
                "ebook_price": 9.99
            },
            {
                "title": "Introduction to Algorithms",
                "author": "Thomas H. Cormen",
                "isbn": "9780262033848",
                "publisher": "MIT Press",
                "publication_date": date(2009, 7, 31),
                "category": "Technology",
                "description": "The standard university textbook for algorithm analysis, design, and computational complexity.",
                "is_ebook": True,
                "ebook_price": 49.99
            },
            {
                "title": "The Great Gatsby",
                "author": "F. Scott Fitzgerald",
                "isbn": "9780743273565",
                "publisher": "Scribner",
                "publication_date": date(2004, 9, 30),
                "category": "Fiction",
                "description": "The story of the mysteriously wealthy Jay Gatsby and his love for the beautiful Daisy Buchanan.",
                "is_ebook": False,
                "ebook_price": 0.00
            },
            {
                "title": "Sapiens: A Brief History of Humankind",
                "author": "Yuval Noah Harari",
                "isbn": "9780062316097",
                "publisher": "Harper",
                "publication_date": date(2015, 2, 10),
                "category": "History",
                "description": "An examination of the history of Homo sapiens, tracing from ancient humans to the present day.",
                "is_ebook": True,
                "ebook_price": 14.99
            },
            {
                "title": "Steve Jobs",
                "author": "Walter Isaacson",
                "isbn": "9781451648539",
                "publisher": "Simon & Schuster",
                "publication_date": date(2011, 10, 24),
                "category": "Biography",
                "description": "The exclusive biography of Apple co-founder Steve Jobs, based on numerous interviews over two years.",
                "is_ebook": False,
                "ebook_price": 0.00
            },
            {
                "title": "Clean Code",
                "author": "Robert C. Martin",
                "isbn": "9780132350884",
                "publisher": "Prentice Hall",
                "publication_date": date(2008, 8, 1),
                "category": "Technology",
                "description": "A handbook of agile software craftsmanship, filled with code examples showing how to clean up bad code.",
                "is_ebook": True,
                "ebook_price": 24.99
            }
        ]

        dummy_pdf_content = b"%PDF-1.4 ... Dummy Scholarly E-Book Content for Digital Library ..."

        for b_info in books_data:
            book, created = Book.objects.get_or_create(
                isbn=b_info["isbn"],
                defaults={
                    "title": b_info["title"],
                    "author": b_info["author"],
                    "publisher": b_info["publisher"],
                    "publication_date": b_info["publication_date"],
                    "category": b_info["category"],
                    "description": b_info["description"],
                    "is_ebook": b_info["is_ebook"],
                    "ebook_price": b_info["ebook_price"]
                }
            )
            if created and book.is_ebook:
                # Add dummy file
                filename = f"{book.isbn}.pdf"
                book.ebook_file.save(filename, ContentFile(dummy_pdf_content), save=True)

        self.stdout.write("- Created sample books and associated e-book files.")

        # 4. Create Book Instances (copies) distributed across branches
        all_books = Book.objects.all()
        branches = [b_central, b_west, b_tech]
        
        # We delete existing copies to reset cleanly
        BookInstance.objects.all().delete()
        
        instances = []
        for idx, book in enumerate(all_books):
            # Create 2 copies at different branches
            br1 = branches[idx % 3]
            br2 = branches[(idx + 1) % 3]
            
            inst1 = BookInstance.objects.create(
                book=book,
                branch=br1,
                status="available"
            )
            inst2 = BookInstance.objects.create(
                book=book,
                branch=br2,
                status="available"
            )
            instances.append(inst1)
            instances.append(inst2)
        
        self.stdout.write(f"- Created {len(instances)} physical book copies distributed across branches.")

        # 5. Pre-populate Loans (Borrowing History)
        # Ensure we clean previous transactions to stay consistent
        Loan.objects.all().delete()
        Reservation.objects.all().delete()
        
        # Loan 1: Returned Loan (History)
        l_returned = Loan.objects.create(
            book_instance=instances[0], # first copy
            member=member_user,
            issue_date=timezone.now().date() - timedelta(days=20),
            due_date=timezone.now().date() - timedelta(days=6),
            return_date=timezone.now().date() - timedelta(days=6),
            status="returned"
        )
        # Mark book instance available again
        instances[0].status = "available"
        instances[0].save()

        # Loan 2: Active Loan (On-time)
        l_active = Loan.objects.create(
            book_instance=instances[1],
            member=member_user,
            issue_date=timezone.now().date() - timedelta(days=5),
            due_date=timezone.now().date() + timedelta(days=9),
            status="issued"
        )
        instances[1].status = "borrowed"
        instances[1].save()

        # Loan 3: Overdue Loan (With outstanding fine)
        # Borrowed 15 days ago, due 5 days ago, not returned.
        l_overdue = Loan.objects.create(
            book_instance=instances[2],
            member=member_user,
            issue_date=timezone.now().date() - timedelta(days=15),
            due_date=timezone.now().date() - timedelta(days=5),
            status="overdue"
        )
        instances[2].status = "borrowed"
        instances[2].save()

        # Create Fine for Loan 3
        # due date was 5 days ago, daily fine is $1, so $5 overdue fine
        fine_amount = l_overdue.get_fine_amount()
        Fine.objects.create(
            loan=l_overdue,
            amount=fine_amount,
            paid=False
        )

        self.stdout.write("- Generated transaction history: 1 returned, 1 active, and 1 overdue loan with fine.")

        # 6. Create active reservations
        # Reserve instance 3 (which should be available)
        r1 = Reservation.objects.create(
            book=instances[3].book,
            member=member_user,
            branch=instances[3].branch,
            status="pending"
        )
        
        # Set copy status to reserved
        instances[3].status = "reserved"
        instances[3].save()

        self.stdout.write("- Generated active book reservations.")
        self.stdout.write("Database seeded successfully!")
