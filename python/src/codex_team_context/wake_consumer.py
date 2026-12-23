"""One bounded local revalidation for a pre-existing native receipt. No transport."""
import sys
from pathlib import Path

from . import discovery as ds
from .discovery_front import canonical, pin
from .wake import private


def consume_checked(wake, method, request, turn, expected, evidence, verify):
    """Trusted adapter supplies immutable evidence files and a fresh ticket check.

    The only recoverable failure is Operator.unchanged rejecting an atomic
    replacement of state.json before publish. Any change in the event ledger
    fails closed, including a possibly successful concurrent write.
    """
    ds.check(method in ('claim', 'submit') and turn and expected, 'consumer')
    cfg = private(wake.config, 16384)
    registry = Path(cfg['registry'])
    state = Path(cfg['statePath'])
    directory = registry.with_name(registry.name + '.discovery') / ds.digest(
        [cfg['registryId'], cfg['teamId']])
    ledger = directory / 'wake-v1.json'
    protected = [wake.config, wake.permit, registry, Path(cfg['node']),
                 Path(cfg['runtimeRoot']) / 'src/registry-adapter.mjs',
                 directory / 'control.json', *evidence]

    def pins():
        return [pin(canonical(str(p))) for p in protected]

    frozen = pins()
    old = pin(canonical(str(state)))
    original = pin(ledger)
    identity = ds.digest([method, request, turn, expected, wake.key])

    def attempt():
        verify()
        ds.check(frozen == pins() and identity == ds.digest(
            [method, request, turn, expected, wake.key]), 'input changed')
        result = wake.consume(method, request, turn, expected)
        verify()
        ds.check(frozen == pins(), 'changed after consumption')
        return result

    try:
        return attempt()
    except ds.Denied as error:
        if error.args != ('snapshot changed',):
            raise
        fresh = pin(canonical(str(state)))
        if fresh[:2] == old[:2] or frozen != pins() or original != pin(ledger):
            raise
        print('snapshot changed: state.json replaced, ledger unchanged; revalidating once',
              file=sys.stderr, flush=True)
    result = attempt()
    ds.check(pin(state) == fresh, 'snapshot changed again')
    return dict(result, recovery={'cause': 'snapshot changed', 'rechecks': 1})
