from accounts.models import DataScope

def get_scoped_queryset(queryset, user, branch_field='branch', user_field=None):
    """
    Enforces branch and data scoping based on the user's role, data_scope, and branch.
    - Superusers and users with data_scope == ALL can view all records.
    - BRANCH scope restricts results to the user's branch.
    - PERSONAL scope restricts results to records created by or assigned to the user.
    """
    if not user or not user.is_authenticated:
        return queryset.none()

    if user.is_superuser or getattr(user, 'data_scope', '') == DataScope.ALL:
        return queryset

    if user.data_scope == DataScope.PERSONAL:
        if user_field:
            return queryset.filter(**{user_field: user})
        if not user.branch_id:
            return queryset.none()
        return queryset.filter(**{branch_field: user.branch})

    if user.data_scope == DataScope.BRANCH:
        if not user.branch_id:
            return queryset.none()
        return queryset.filter(**{branch_field: user.branch})

    return queryset.none()


def get_scoped_stock(product, user):
    """Return company-wide stock only for ALL scope, otherwise branch stock."""
    if not user or not user.is_authenticated:
        return 0

    if user.is_superuser or getattr(user, 'data_scope', '') == DataScope.ALL:
        return product.get_current_stock()

    if user.branch_id and user.data_scope in [DataScope.BRANCH, DataScope.PERSONAL]:
        return product.get_current_stock(branch=user.branch)

    return 0
