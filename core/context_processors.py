def operations(request):
    """Number of students waiting for verification, for staff navigation only."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or not user.is_staff:
        return {}
    if not user.has_perm('users.change_studentprofile'):
        return {}
    from users.models import StudentProfile
    return {'can_verify_students': True, 'pending_verifications': StudentProfile.objects.awaiting_review().count()}
