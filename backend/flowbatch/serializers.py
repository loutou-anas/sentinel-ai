from rest_framework import serializers
from .models import BatchUpload

class BatchSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username",read_only=True)
    result_available = serializers.SerializerMethodField()
    class Meta:
        model = BatchUpload
        fields = (
            "id","owner","filename","size_bytes","status","model_run_id","created_at",
            "started_at","finished_at","rows_total","predicted_benign","predicted_attack",
            "abstained","preview","error","result_available",
        )
        read_only_fields = fields

    def get_result_available(self,obj):
        return bool(obj.status == BatchUpload.Status.COMPLETED and obj.result_file)
