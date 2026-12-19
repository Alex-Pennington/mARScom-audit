"""Move cooperating software writers off foreground CPUs within the original CPU budget."""

# Keep two foreground CPUs when there are at least three available and two were requested.
# On two CPUs the foreground must share one CPU among its own threads.
replacement={'idle':'compact','reserve':'compact','compact-idle':'compact',
             'split':'dual3','dual3-idle':'dual3',
             'compact':'compact','dual3':'dual3','split3':'split3'}


def resolve(request,approved):
    target=replacement[request]
    if target not in approved:
        raise ValueError(f'{target} did not pass all required runs')
    return target
