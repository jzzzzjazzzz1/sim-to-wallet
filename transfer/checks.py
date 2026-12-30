from django.core.checks import Error, register


@register()
def fee_beats_recharge_bonus(app_configs, **kwargs):
    """Stop the app starting if top-up-then-transfer would make a profit."""
    from . import services

    # Worst case per wallet: Khalti's rate, or eSewa's flat points on the
    # smallest amount that earns them.
    esewa_min = max(services.ESEWA_POINTS_MIN_AMOUNT, services.MIN_AMOUNT)
    points_rate = max(services.KHALTI_POINT_RATE, services.ESEWA_POINTS / esewa_min)
    giveback = services.MAX_RECHARGE_BONUS_RATE + points_rate
    if services.FEE_RATE > giveback:
        return []
    return [Error(
        f"Transfer fee {services.FEE_RATE:.2%} must be higher than the recharge bonus "
        f"plus points ({giveback:.2%}), or people can earn money by topping up "
        "and transferring.",
        hint="Raise FEE_RATE, ESEWA_POINTS_MIN_AMOUNT, or update MAX_RECHARGE_BONUS_RATE "
             "in transfer/services.py.",
        id="transfer.E001",
    )]
