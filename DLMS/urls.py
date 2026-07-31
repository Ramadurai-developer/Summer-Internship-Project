from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    
    # Dashboards & Portal
    path('', views.home_view, name='home'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('profile/save-card/', views.save_card_details, name='save_card'),
    
    # Catalog
    path('catalog/', views.catalog_view, name='catalog'),
    path('book/<int:book_id>/', views.book_detail_view, name='book_detail'),
    path('book/<int:book_id>/reserve/', views.reserve_book, name='reserve_book'),
    path('reservation/cancel/<int:reservation_id>/', views.cancel_reservation, name='cancel_reservation'),
    
    # E-Book
    path('book/<int:book_id>/buy/', views.buy_ebook, name='buy_ebook'),
    path('book/<int:book_id>/download/', views.download_ebook, name='download_ebook'),
    
    # Fines
    path('fine/pay/<int:fine_id>/', views.pay_fine, name='pay_fine'),
    
    # Reading lists
    path('reading-list/create/', views.create_reading_list, name='create_reading_list'),
    path('reading-list/<int:list_id>/add/<int:book_id>/', views.add_to_reading_list, name='add_to_reading_list'),
    
    # Librarian Operations
    path('librarian/checkout/', views.checkout_scanner_view, name='checkout_scanner'),
    path('librarian/issue/', views.issue_book_instance, name='issue_book'),
    path('librarian/return/', views.return_book_instance, name='return_book'),
    path('librarian/fulfill-reserve/<int:reservation_id>/', views.fulfill_reservation_view, name='fulfill_reservation'),
    path('librarian/import/', views.import_csv_view, name='import_csv'),
    
    # Dynamic QR code
    path('qr/<uuid:instance_id>/', views.qr_code_view, name='qr_code'),
]
