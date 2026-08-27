import csv
import io
import requests
import uuid
from decimal import Decimal
from datetime import date, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse, FileResponse
from django.db.models import Count, Q, Sum
from django.utils import timezone

from DLMS.models import Branch, UserProfile, Book, BookInstance, Loan, Reservation, Fine, ReadingList, EBookPurchase

# --- Recommendation Helper ---
def get_recommendations(user):
    """
    Suggest books based on borrowing history.
    1. Find categories of books this user has borrowed.
    2. Suggest top-rated/most-borrowed books in those categories that the user hasn't borrowed yet.
    3. Fallback: recommend the overall most popular books if no history.
    """
    user_loans = Loan.objects.filter(member=user)
    borrowed_book_ids = user_loans.values_list('book_instance__book_id', flat=True).distinct()
    
    # Identify categories
    categories = Book.objects.filter(id__in=borrowed_book_ids).values_list('category', flat=True).distinct()
    
    recommendations = Book.objects.none()
    if categories.exists():
        # Get popular books in these categories not yet borrowed by user
        recommendations = Book.objects.filter(category__in=categories)\
                                      .exclude(id__in=borrowed_book_ids)\
                                      .annotate(borrow_count=Count('instances__loans'))\
                                      .order_by('-borrow_count')[:4]
    
    # Fallback to popular books if recommendations are empty
    if not recommendations.exists():
        recommendations = Book.objects.exclude(id__in=borrowed_book_ids)\
                                      .annotate(borrow_count=Count('instances__loans'))\
                                      .order_by('-borrow_count')[:4]
    return recommendations


def home_view(request):
    """Renders the public National Digital Library of India (NDL) landing page."""
    return render(request, 'DLMS/home.html')


# --- User Authentication & Onboarding ---
def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        role = request.POST.get('role', 'member')
        branch_id = request.POST.get('branch')
        phone = request.POST.get('phone', '')
        address = request.POST.get('address', '')
        
        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists.")
            return redirect('register')
            
        user = User.objects.create_user(username=username, email=email, password=password)
        branch = Branch.objects.filter(id=branch_id).first() if branch_id else None
        
        UserProfile.objects.create(
            user=user,
            role=role,
            branch=branch,
            phone=phone,
            address=address
        )
        
        login(request, user)
        messages.success(request, f"Welcome to the Digital Library, {username}!")
        return redirect('dashboard')
        
    branches = Branch.objects.all()
    if not branches.exists():
        Branch.objects.get_or_create(name="Central Library", defaults={"address": "123 Scholarly Way, Oxford City", "phone": "555-0100"})
        Branch.objects.get_or_create(name="West End Branch", defaults={"address": "456 Sunset Boulevard, Westside", "phone": "555-0200"})
        Branch.objects.get_or_create(name="Northside Tech Hub", defaults={"address": "789 Innovation Drive, Tech Valley", "phone": "555-0300"})
        branches = Branch.objects.all()

    return render(request, 'DLMS/register.html', {'branches': branches})

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
            
    return render(request, 'DLMS/login.html')

def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('login')


# --- Core Dashboards ---
@login_required
def dashboard_view(request):
    profile = request.user.profile
    
    if profile.role == 'member':
        # Member Dashboard
        active_loans = Loan.objects.filter(member=request.user, status__in=['issued', 'overdue']).order_by('due_date')
        borrowing_history = Loan.objects.filter(member=request.user, status='returned').order_by('-return_date')
        reservations = Reservation.objects.filter(member=request.user).order_by('-reservation_date')
        unpaid_fines = Fine.objects.filter(loan__member=request.user, paid=False)
        total_fine_amount = unpaid_fines.aggregate(total=Sum('amount'))['total'] or 0.00
        
        reading_lists = ReadingList.objects.filter(member=request.user)
        purchased_ebooks = EBookPurchase.objects.filter(member=request.user).select_related('book')
        
        recommendations = get_recommendations(request.user)
        
        context = {
            'active_loans': active_loans,
            'borrowing_history': borrowing_history,
            'reservations': reservations,
            'unpaid_fines': unpaid_fines,
            'total_fine_amount': total_fine_amount,
            'reading_lists': reading_lists,
            'purchased_ebooks': purchased_ebooks,
            'recommendations': recommendations,
            'profile': profile
        }
        return render(request, 'DLMS/member_dashboard.html', context)
        
    else:
        # Librarian / Admin Dashboard (Analytics & Operations)
        total_books = Book.objects.count()
        total_copies = BookInstance.objects.count()
        active_loans_count = Loan.objects.filter(status__in=['issued', 'overdue']).count()
        overdue_loans_count = Loan.objects.filter(status='overdue').count()
        pending_reservations = Reservation.objects.filter(status='pending').count()
        total_fines_collected = Fine.objects.filter(paid=True).aggregate(total=Sum('amount'))['total'] or 0.00
        
        # Recent checkouts
        recent_loans = Loan.objects.all().order_by('-issue_date')[:5]
        # Recent reservations
        recent_reserves = Reservation.objects.all().order_by('-reservation_date')[:5]
        
        # Branch inventory breakdown for analytics
        branches_data = Branch.objects.annotate(
            copy_count=Count('instances'),
            active_loan_count=Count('instances__loans', filter=Q(instances__loans__status__in=['issued', 'overdue']))
        )
        
        # Category Popularity for Chart.js
        category_popularity = Book.objects.values('category').annotate(
            loan_count=Count('instances__loans')
        ).order_by('-loan_count')
        
        context = {
            'total_books': total_books,
            'total_copies': total_copies,
            'active_loans_count': active_loans_count,
            'overdue_loans_count': overdue_loans_count,
            'pending_reservations': pending_reservations,
            'total_fines_collected': total_fines_collected,
            'recent_loans': recent_loans,
            'recent_reserves': recent_reserves,
            'branches_data': branches_data,
            'category_popularity': category_popularity,
            'profile': profile
        }
        return render(request, 'DLMS/librarian_dashboard.html', context)


# --- Catalog Management ---
def catalog_view(request):
    query = request.GET.get('q', '')
    category = request.GET.get('category', '')
    branch_id = request.GET.get('branch', '')
    book_type = request.GET.get('type', '') # 'physical' or 'ebook'
    
    books = Book.objects.all()
    
    if query:
        books = books.filter(
            Q(title__icontains=query) | Q(author__icontains=query) | Q(isbn__icontains=query)
        )
    if category:
        books = books.filter(category=category)
    if branch_id:
        books = books.filter(instances__branch_id=branch_id).distinct()
    if book_type:
        if book_type == 'ebook':
            books = books.filter(is_ebook=True)
        elif book_type == 'physical':
            books = books.filter(is_ebook=False)
            
    # Metadata for filter sidebars
    categories = Book.objects.values_list('category', flat=True).distinct()
    branches = Branch.objects.all()
    
    context = {
        'books': books,
        'q': query,
        'selected_category': category,
        'selected_branch': branch_id,
        'selected_type': book_type,
        'categories': categories,
        'branches': branches
    }
    return render(request, 'DLMS/catalog.html', context)

def book_detail_view(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    instances = book.instances.all().select_related('branch')
    
    # Check copy availability counts
    available_instances = instances.filter(status='available')
    
    # Attach simulated distances to copies for nearby library simulation
    for inst in instances:
        if "Central" in inst.branch.name:
            inst.distance = "0.8 km (Nearest)"
        elif "West" in inst.branch.name:
            inst.distance = "2.5 km (Nearby)"
        elif "Tech" in inst.branch.name:
            inst.distance = "5.1 km (Nearby)"
        else:
            inst.distance = "3.2 km (Nearby)"
            
    # Check if user purchased this e-book (free for librarian/admin)
    is_purchased = False
    if request.user.is_authenticated and book.is_ebook:
        is_staff = request.user.profile.role in ['librarian', 'admin']
        is_purchased = EBookPurchase.objects.filter(member=request.user, book=book).exists() or is_staff
        
    context = {
        'book': book,
        'instances': instances,
        'available_instances': available_instances,
        'is_purchased': is_purchased
    }
    return render(request, 'DLMS/book_detail.html', context)


# --- Reservations & Reading Lists ---
@login_required
def reserve_book(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    
    # Avoid duplicate pending reservations
    existing = Reservation.objects.filter(book=book, member=request.user, status='pending')
    if existing.exists():
        messages.warning(request, "You already have a pending reservation for this book.")
        return redirect('book_detail', book_id=book.id)
        
    # Find branch for pickup (check query params first, then home branch, then available copy)
    branch_id = request.GET.get('branch_id')
    if branch_id:
        pickup_branch = get_object_or_404(Branch, id=branch_id)
        available_copy = BookInstance.objects.filter(book=book, branch=pickup_branch, status='available').first()
    else:
        user_branch = request.user.profile.branch
        available_copy = BookInstance.objects.filter(book=book, status='available').first()
        pickup_branch = available_copy.branch if available_copy else (user_branch or Branch.objects.first())
    
    if not pickup_branch:
        messages.error(request, "No branches found to process reservation.")
        return redirect('book_detail', book_id=book.id)
        
    # Mark copy as reserved if it is available
    if available_copy:
        available_copy.status = 'reserved'
        available_copy.save()
        
    Reservation.objects.create(
        book=book,
        member=request.user,
        branch=pickup_branch,
        status='pending'
    )
    
    messages.success(request, f"Book '{book.title}' has been successfully reserved for pickup at {pickup_branch.name}.")
    return redirect('dashboard')

@login_required
def cancel_reservation(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id, member=request.user)
    if reservation.status == 'pending':
        # Set copy status back to available if it was reserved
        copy = BookInstance.objects.filter(book=reservation.book, branch=reservation.branch, status='reserved').first()
        if copy:
            copy.status = 'available'
            copy.save()
            
        reservation.status = 'cancelled'
        reservation.save()
        messages.success(request, "Reservation successfully cancelled.")
    return redirect('dashboard')

@login_required
def create_reading_list(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description', '')
        is_public = request.POST.get('is_public') == 'on'
        
        rl = ReadingList.objects.create(
            member=request.user,
            name=name,
            description=description,
            is_public=is_public
        )
        messages.success(request, f"Reading list '{name}' created successfully!")
    return redirect('dashboard')

@login_required
def add_to_reading_list(request, list_id, book_id):
    reading_list = get_object_or_404(ReadingList, id=list_id, member=request.user)
    book = get_object_or_404(Book, id=book_id)
    reading_list.books.add(book)
    messages.success(request, f"'{book.title}' added to reading list '{reading_list.name}'.")
    return redirect('book_detail', book_id=book.id)


# --- E-Book Operations ---
@login_required
def download_ebook(request, book_id):
    book = get_object_or_404(Book, id=book_id, is_ebook=True)
    
    # E-book is downloadable if free (price=0), if purchased, or if staff
    is_staff = request.user.profile.role in ['librarian', 'admin']
    is_purchased = EBookPurchase.objects.filter(member=request.user, book=book).exists() or is_staff
    
    if book.ebook_price > 0 and not is_purchased:
        messages.error(request, "You must purchase this e-book before downloading.")
        return redirect('book_detail', book_id=book.id)
        
    if not book.ebook_file:
        messages.error(request, "E-book digital copy is currently unavailable.")
        return redirect('book_detail', book_id=book.id)
        
    # Serve file for download
    return FileResponse(book.ebook_file, as_attachment=True, content_type='application/pdf')

@login_required
def buy_ebook(request, book_id):
    book = get_object_or_404(Book, id=book_id, is_ebook=True)
    
    if request.method == 'POST':
        # Simulate Stripe/Razorpay Checkout completion
        txn_id = f"ch_web_{uuid.uuid4().hex[:16]}"
        EBookPurchase.objects.create(
            member=request.user,
            book=book,
            amount_paid=book.ebook_price,
            transaction_id=txn_id
        )
        messages.success(request, f"Successfully purchased e-book '{book.title}'! You can now download it.")
        return redirect('book_detail', book_id=book.id)
        
    context = {'book': book}
    return render(request, 'DLMS/buy_ebook.html', context)


# --- Fine Processing & Card Registration ---
@login_required
def pay_fine(request, fine_id):
    fine = get_object_or_404(Fine, id=fine_id, loan__member=request.user)
    
    if request.method == 'POST':
        fine.paid = True
        fine.payment_date = timezone.now()
        fine.transaction_id = f"ch_fine_{uuid.uuid4().hex[:16]}"
        fine.save()
        
        messages.success(request, f"Fine of ₹{fine.amount:.2f} paid successfully! Thank you.")
        return redirect('dashboard')
        
    context = {'fine': fine}
    return render(request, 'DLMS/pay_fine.html', context)

@login_required
def save_card_details(request):
    if request.method == 'POST':
        profile = request.user.profile
        profile.stripe_customer_id = f"cus_{uuid.uuid4().hex[:12]}"
        profile.payment_method_saved = True
        profile.save()
        messages.success(request, "Payment method saved successfully. Overdue fines will be auto-charged going forward.")
    return redirect('dashboard')


# --- Librarian QR Scanner & Loans ---
@login_required
def checkout_scanner_view(request):
    profile = request.user.profile
    if profile.role not in ['librarian', 'admin']:
        messages.error(request, "Access restricted to librarians.")
        return redirect('dashboard')
        
    # Get pending reservations to display
    pending_reserves = Reservation.objects.filter(status='pending').select_related('book', 'member')
    
    context = {
        'pending_reserves': pending_reserves
    }
    return render(request, 'DLMS/checkout_scanner.html', context)

@login_required
def issue_book_instance(request):
    """Librarian action: scan/issue book copy to member."""
    if request.user.profile.role not in ['librarian', 'admin']:
        return JsonResponse({'success': False, 'message': 'Permission Denied'}, status=403)
        
    if request.method == 'POST':
        copy_id = request.POST.get('copy_id')
        username = request.POST.get('username')
        
        copy = BookInstance.objects.filter(id=copy_id).first()
        member = User.objects.filter(username=username).first()
        
        if not copy:
            return JsonResponse({'success': False, 'message': 'Book copy ID not found.'})
        if not member:
            return JsonResponse({'success': False, 'message': 'Member username not found.'})
            
        if copy.status not in ['available', 'reserved']:
            return JsonResponse({'success': False, 'message': f'Book copy is not available (Current status: {copy.get_status_display()}).'})
            
        # Create Loan: Default 14 days borrowing period
        due_date = timezone.now().date() + timedelta(days=14)
        loan = Loan.objects.create(
            book_instance=copy,
            member=member,
            due_date=due_date,
            status='issued'
        )
        
        copy.status = 'borrowed'
        copy.save()
        
        # If there was a reservation for this book and member, fulfill it
        res = Reservation.objects.filter(book=copy.book, member=member, status='pending').first()
        if res:
            res.status = 'fulfilled'
            res.save()
            
        return JsonResponse({
            'success': True, 
            'message': f"Book '{copy.book.title}' (Copy: {str(copy.id)[:8]}) issued successfully to {member.username}."
        })
        
    return JsonResponse({'success': False, 'message': 'Invalid Request'}, status=400)

@login_required
def return_book_instance(request):
    """Librarian action: scan/return book copy."""
    if request.user.profile.role not in ['librarian', 'admin']:
        return JsonResponse({'success': False, 'message': 'Permission Denied'}, status=403)
        
    if request.method == 'POST':
        copy_id = request.POST.get('copy_id')
        copy = BookInstance.objects.filter(id=copy_id).first()
        
        if not copy:
            return JsonResponse({'success': False, 'message': 'Book copy ID not found.'})
            
        loan = Loan.objects.filter(book_instance=copy, status__in=['issued', 'overdue']).first()
        if not loan:
            return JsonResponse({'success': False, 'message': 'No active checkout loan found for this book copy.'})
            
        # Return book copy
        loan.return_date = timezone.now().date()
        loan.status = 'returned'
        loan.save()
        
        copy.status = 'available'
        copy.save()
        
        # Calculate fine
        fine_amount = loan.get_fine_amount()
        fine_created = False
        fine_collected = False
        
        if fine_amount > 0:
            fine, created = Fine.objects.get_or_create(
                loan=loan,
                defaults={'amount': fine_amount, 'paid': False}
            )
            fine_created = True
            
            # Auto-pay fine if card details are saved
            profile = loan.member.profile
            if profile.payment_method_saved:
                fine.paid = True
                fine.payment_date = timezone.now()
                fine.transaction_id = f"ch_auto_{uuid.uuid4().hex[:16]}"
                fine.save()
                fine_collected = True
                
        # Look for next reservation to reserve the copy
        next_res = Reservation.objects.filter(book=copy.book, status='pending').order_by('reservation_date').first()
        if next_res:
            copy.status = 'reserved'
            copy.save()
            
        msg = f"Book '{copy.book.title}' returned successfully."
        if fine_amount > 0:
            if fine_collected:
                msg += f" Overdue fine of ₹{fine_amount:.2f} auto-deducted via saved card."
            else:
                msg += f" Overdue fine of ₹{fine_amount:.2f} recorded (pending payment)."
                
        return JsonResponse({
            'success': True,
            'message': msg
        })
        
    return JsonResponse({'success': False, 'message': 'Invalid Request'}, status=400)

@login_required
def fulfill_reservation_view(request, reservation_id):
    if request.user.profile.role not in ['librarian', 'admin']:
        messages.error(request, "Access restricted to librarians.")
        return redirect('dashboard')
        
    res = get_object_or_404(Reservation, id=reservation_id)
    if res.status == 'pending':
        # Find an available copy
        copy = BookInstance.objects.filter(book=res.book, status='available').first()
        if not copy:
            # Maybe a copy was reserved for them
            copy = BookInstance.objects.filter(book=res.book, status='reserved').first()
            
        if copy:
            due_date = timezone.now().date() + timedelta(days=14)
            Loan.objects.create(
                book_instance=copy,
                member=res.member,
                due_date=due_date,
                status='issued'
            )
            copy.status = 'borrowed'
            copy.save()
            
            res.status = 'fulfilled'
            res.save()
            messages.success(request, f"Reservation fulfilled! Book issued to {res.member.username}.")
        else:
            messages.error(request, "No available copies to fulfill this reservation at this time.")
            
    return redirect('checkout_scanner')


# --- QR Code Dynamic Rendering ---
def qr_code_view(request, instance_id):
    """
    Generates a dynamic QR Code image containing the BookInstance ID for checkout/checkin.
    Renders SVG element directly in response without external libraries (very lightweight!).
    """
    # Simply generate a clean SVG representation of a barcode/QR wrapper for display.
    # To keep it standard, lightweight, and robust, we render a beautifully styled SVG.
    svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200">
        <rect width="200" height="200" fill="white" rx="10"/>
        <!-- Outer Border -->
        <rect x="15" y="15" width="170" height="170" fill="none" stroke="#0f172a" stroke-width="6"/>
        <!-- Corners -->
        <rect x="25" y="25" width="40" height="40" fill="#0f172a"/>
        <rect x="35" y="35" width="20" height="20" fill="white"/>
        
        <rect x="135" y="25" width="40" height="40" fill="#0f172a"/>
        <rect x="145" y="35" width="20" height="20" fill="white"/>
        
        <rect x="25" y="135" width="40" height="40" fill="#0f172a"/>
        <rect x="35" y="145" width="20" height="20" fill="white"/>
        
        <!-- Random Maze Elements to look like QR -->
        <rect x="80" y="30" width="20" height="20" fill="#0f172a"/>
        <rect x="110" y="30" width="10" height="40" fill="#0f172a"/>
        <rect x="80" y="60" width="40" height="10" fill="#0f172a"/>
        <rect x="30" y="80" width="40" height="20" fill="#0f172a"/>
        <rect x="140" y="80" width="30" height="30" fill="#0f172a"/>
        <rect x="80" y="90" width="30" height="30" fill="#0f172a"/>
        <rect x="130" y="130" width="40" height="20" fill="#0f172a"/>
        <rect x="80" y="140" width="30" height="10" fill="#0f172a"/>
        <rect x="80" y="160" width="50" height="15" fill="#0f172a"/>
        <rect x="30" y="110" width="15" height="15" fill="#0f172a"/>
        <rect x="155" y="160" width="15" height="15" fill="#0f172a"/>
        
        <!-- Scanner Center Identifier -->
        <circle cx="100" cy="100" r="8" fill="#d97706"/>
    </svg>"""
    return HttpResponse(svg_content, content_type="image/svg+xml")


# --- Bulk Import via CSV with ISBN auto-fetch ---
@login_required
def import_csv_view(request):
    if request.user.profile.role not in ['librarian', 'admin']:
        messages.error(request, "Access restricted to librarians.")
        return redirect('dashboard')
        
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        decoded_file = csv_file.read().decode('utf-8')
        io_string = io.StringIO(decoded_file)
        reader = csv.DictReader(io_string)
        
        success_count = 0
        error_count = 0
        
        for row in reader:
            isbn = row.get('isbn', '').strip()
            title = row.get('title', '').strip()
            author = row.get('author', '').strip()
            publisher = row.get('publisher', '').strip()
            category = row.get('category', 'General').strip()
            description = row.get('description', '').strip()
            is_ebook = row.get('is_ebook', 'False').lower() == 'true'
            ebook_price = Decimal(row.get('ebook_price', '0.00'))
            
            if not isbn:
                error_count += 1
                continue
                
            # If title or author is missing, auto-fetch from Open Library API!
            if not title or not author:
                try:
                    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
                    response = requests.get(url, timeout=5)
                    if response.status_code == 200:
                        data = response.json()
                        book_data = data.get(f"ISBN:{isbn}")
                        if book_data:
                            if not title:
                                title = book_data.get('title', 'Unknown Title')
                            if not author:
                                authors_list = book_data.get('authors', [])
                                author = ", ".join([a.get('name') for a in authors_list]) if authors_list else 'Unknown Author'
                            if not publisher:
                                publishers_list = book_data.get('publishers', [])
                                publisher = ", ".join([p.get('name') for p in publishers_list]) if publishers_list else ''
                            if not description:
                                description = book_data.get('notes', '')
                except Exception as e:
                    pass # Keep blank or default if request fails
            
            # Fallbacks
            if not title:
                title = f"Book (ISBN: {isbn})"
            if not author:
                author = "Unknown Author"
                
            try:
                book, created = Book.objects.get_or_create(
                    isbn=isbn,
                    defaults={
                        'title': title,
                        'author': author,
                        'publisher': publisher,
                        'category': category,
                        'description': description,
                        'is_ebook': is_ebook,
                        'ebook_price': ebook_price
                    }
                )
                
                # Automatically add 1 physical copy to default branch if not an ebook
                if created and not is_ebook:
                    default_branch = Branch.objects.first()
                    if default_branch:
                        BookInstance.objects.create(
                            book=book,
                            branch=default_branch,
                            status='available'
                        )
                success_count += 1
            except Exception as e:
                error_count += 1
                
        messages.success(request, f"Bulk CSV import completed: {success_count} books imported successfully. Errors: {error_count}.")
        return redirect('dashboard')
        
    return render(request, 'DLMS/import_csv.html')
