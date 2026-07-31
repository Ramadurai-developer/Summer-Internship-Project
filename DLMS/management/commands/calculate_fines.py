import uuid
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.core.mail import send_mail
from DLMS.models import Loan, Fine

class Command(BaseCommand):
    help = "Scan all active loans, mark overdue ones, update or create fines, auto-deduct fine via Stripe, and log overdue emails."

    def handle(self, *args, **options):
        self.stdout.write("Running fine calculation and overdue sweep...")
        
        today = timezone.now().date()
        
        # 1. Fetch issued loans that are past due date
        unreturned_loans = Loan.objects.filter(status__in=['issued', 'overdue'])
        
        overdue_count = 0
        deduction_count = 0
        email_count = 0
        
        for loan in unreturned_loans:
            is_overdue = loan.check_overdue()
            if not is_overdue:
                continue
            
            overdue_count += 1
            fine_amount = loan.get_fine_amount()
            
            # Create or update Fine
            fine, created = Fine.objects.get_or_create(
                loan=loan,
                defaults={'amount': fine_amount, 'paid': False}
            )
            if not created and not fine.paid:
                fine.amount = fine_amount
                fine.save()
            
            # Check if user has saved payment details for auto-deduction
            profile = loan.member.profile
            if not fine.paid and profile.payment_method_saved:
                # Auto deduction simulated
                fine.paid = True
                fine.payment_date = timezone.now()
                fine.transaction_id = f"ch_auto_{uuid.uuid4().hex[:16]}"
                fine.save()
                deduction_count += 1
                
                # Log invoice simulation
                self.stdout.write(
                    f"Auto-Charged User '{loan.member.username}' ₹{fine.amount:.2f} for overdue book "
                    f"'{loan.book_instance.book.title}' using saved Stripe customer ID '{profile.stripe_customer_id}'."
                )
                
                # Send email invoice
                send_mail(
                    subject="Invoice: Automated Library Fine Payment Confirmation",
                    message=(
                        f"Hello {loan.member.username},\n\n"
                        f"This email confirms that an amount of ₹{fine.amount:.2f} has been automatically charged to your "
                        f"saved payment method for the overdue book '{loan.book_instance.book.title}'.\n\n"
                        f"Transaction ID: {fine.transaction_id}\n"
                        f"Thank you for returning books on time.\n\n"
                        f"Sincerely,\nDigital Library Administration"
                    ),
                    from_email="billing@library.com",
                    recipient_list=[loan.member.email],
                    fail_silently=True
                )
            elif not fine.paid:
                # Send overdue alert warning (no auto-deduction)
                email_count += 1
                send_mail(
                    subject="WARNING: Library Book Overdue - Fine Pending",
                    message=(
                        f"Hello {loan.member.username},\n\n"
                        f"Our records indicate that the book '{loan.book_instance.book.title}' was due on {loan.due_date}.\n\n"
                        f"A fine of ₹5.00/day is being charged. Current outstanding fine: ₹{fine.amount:.2f}.\n"
                        f"Please return the book immediately to prevent further fines. You can pay online via Stripe inside your portal.\n\n"
                        f"Sincerely,\nDigital Library Administration"
                    ),
                    from_email="alerts@library.com",
                    recipient_list=[loan.member.email],
                    fail_silently=True
                )
                self.stdout.write(
                    f"Notification: Sent warning email to '{loan.member.username}' for overdue book "
                    f"'{loan.book_instance.book.title}' (Due: {loan.due_date}, Current Fine: ₹{fine_amount:.2f})."
                )
        
        self.stdout.write("Fine calculation completed.")
        self.stdout.write(f"- Total active overdue books checked: {overdue_count}")
        self.stdout.write(f"- Total automatic fine charges executed: {deduction_count}")
        self.stdout.write(f"- Total outstanding fine email warnings sent: {email_count}")
