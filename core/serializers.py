from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Country, OperationalRecord

User = get_user_model()


class CountrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Country
        fields = ("id", "name", "code", "is_active")


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name")


class OperationalRecordSerializer(serializers.ModelSerializer):
    country_name = serializers.CharField(source="country.name", read_only=True)
    program_name = serializers.CharField(source="program.name", read_only=True)

    class Meta:
        model = OperationalRecord
        fields = (
            "id",
            "country",
            "country_name",
            "program",
            "program_name",
            "beneficiary_name",
            "beneficiary_reference",
            "district",
            "status",
            "registration_date",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_by", "created_at", "updated_at")

    def validate(self, attrs):
        country = attrs.get("country", getattr(self.instance, "country", None))
        program = attrs.get("program", getattr(self.instance, "program", None))
        if country and program and program.country_id != country.id:
            raise serializers.ValidationError(
                {"program": "Program must belong to selected country."}
            )
        return attrs
