from rest_framework import serializers

from .models import Payment, Subscription


class SubscriptionSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id",
            "student",
            "student_name",
            "plan",
            "start_date",
            "end_date",
            "is_active",
            "days_remaining",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    payment_kind = serializers.SerializerMethodField()
    payment_label = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id",
            "student",
            "student_name",
            "subscription",
            "plan",
            "method",
            "method_label",
            "amount",
            "status",
            "status_label",
            "payment_kind",
            "payment_label",
            "gateway_reference",
            "created_at",
            "paid_at",
        ]
        read_only_fields = ["id", "created_at"]

    def _offer(self, obj):
        offers = getattr(obj, "_prefetched_offers", None)
        if offers is None:
            offers = list(obj.billing_offers.all())
        return offers[0] if offers else None

    def _installment(self, obj):
        rows = getattr(obj, "_prefetched_installments", None)
        if rows is None:
            rows = list(obj.installment_invoices.all())
        return rows[0] if rows else None

    def get_payment_kind(self, obj):
        if obj.method == "trial":
            return "trial"
        offer = self._offer(obj)
        if offer is not None:
            return "full" if offer.kind == "full_cash" else "offer"
        if self._installment(obj) is not None:
            return "installment"
        if obj.amount and obj.amount >= 990:
            return "full"
        return "other"

    def get_payment_label(self, obj):
        kind = self.get_payment_kind(obj)
        if kind == "trial":
            return "تجربة مجانية"
        if kind == "full":
            return "سداد كامل"
        installment = self._installment(obj)
        if installment is not None:
            return f"القسط {installment.number}"
        offer = self._offer(obj)
        if offer is not None:
            return offer.title or offer.get_kind_display()
        return "دفعة اشتراك"
