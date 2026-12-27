from rest_framework import serializers
from .models import Alert

class AlertSerializer(serializers.ModelSerializer):
    class Meta:
        model = Alert
        fields = ("id", "created_at", "attack_type", "severity", "status",
                  "source_ip", "destination_ip", "protocol", "source", "summary")
        read_only_fields = fields

class StatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Alert
        fields = ("status",)

    def validate_status(self, value):
        allowed = {
            Alert.Status.NEW: {Alert.Status.NEW, Alert.Status.ACKNOWLEDGED, Alert.Status.RESOLVED},
            Alert.Status.ACKNOWLEDGED: {Alert.Status.ACKNOWLEDGED, Alert.Status.RESOLVED},
            Alert.Status.RESOLVED: {Alert.Status.RESOLVED},
        }
        if value not in allowed[self.instance.status]:
            raise serializers.ValidationError("This status transition is not allowed.")
        return value
