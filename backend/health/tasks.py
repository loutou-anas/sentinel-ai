from celery import shared_task

@shared_task
def smoke_test():
    return {"status": "ok", "service": "celery"}
