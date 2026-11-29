from __future__ import annotations

from pathlib import Path

from main_review.static_async_publication_review import run_static_async_publication_review


def _roots(result: dict) -> set[str]:
    return {str(item.get("root_cause")) for item in result.get("findings", [])}


def test_dart_provider_ref_after_await_is_reported(tmp_path: Path) -> None:
    source = tmp_path / "controller.dart"
    source.write_text(
        """
@riverpod
class CategoryController extends _$CategoryController {
  Future<List?> build() async {
    final db = ref.watch(databaseProvider);
    final result = await fetchWithFallback(db);
    final sync = ref.read(syncProvider);
    return result;
  }
}
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["controller.dart"])
    assert "disposed-provider-ref-after-await" in _roots(result)


def test_dart_provider_dependency_captured_before_await_is_clean(tmp_path: Path) -> None:
    source = tmp_path / "controller.dart"
    source.write_text(
        """
@riverpod
class CategoryController extends _$CategoryController {
  Future<List?> build() async {
    final db = ref.watch(databaseProvider);
    final sync = ref.read(syncProvider);
    final result = await fetchWithFallback(db);
    if (sync != null) sync.publish(result);
    return result;
  }
}
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["controller.dart"])
    assert "disposed-provider-ref-after-await" not in _roots(result)


def test_reentrant_loader_without_request_identity_is_reported(tmp_path: Path) -> None:
    source = tmp_path / "Panel.tsx"
    source.write_text(
        """
const load = async (refresh = false) => {
  setLoading(true);
  const rows = await listRows();
  setRows(rows);
  setLoading(false);
};
useEffect(() => { load(); }, []);
<button onClick={() => load(true)} />
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["Panel.tsx"])
    assert "superseded-request-publishes-component-state" in _roots(result)


def test_reentrant_loader_with_request_identity_is_clean(tmp_path: Path) -> None:
    source = tmp_path / "Panel.tsx"
    source.write_text(
        """
const loadRequestIdRef = useRef(0);
const load = async (refresh = false) => {
  const requestId = ++loadRequestIdRef.current;
  setLoading(true);
  const rows = await listRows();
  if (loadRequestIdRef.current !== requestId) return;
  setRows(rows);
  setLoading(false);
};
useEffect(() => { load(); }, []);
<button onClick={() => load(true)} />
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["Panel.tsx"])
    assert "superseded-request-publishes-component-state" not in _roots(result)


def test_session_effect_dispatch_after_await_is_reported(tmp_path: Path) -> None:
    source = tmp_path / "layout.tsx"
    source.write_text(
        """
const { loggedIn, user } = useAppSelector((state) => state.authReducer);
const refresh = async () => {
  const values = await fetchValues();
  dispatch({ type: 'SET_VALUES', payload: values });
};
useEffect(() => {
  refresh();
}, [user]);
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["layout.tsx"])
    assert "stale-session-closure-publishes-after-await" in _roots(result)


def test_session_effect_live_ref_guard_is_clean(tmp_path: Path) -> None:
    source = tmp_path / "layout.tsx"
    source.write_text(
        """
const { loggedIn, user } = useAppSelector((state) => state.authReducer);
const loggedInRef = useRef(loggedIn);
useEffect(() => { loggedInRef.current = loggedIn; }, [loggedIn]);
const refresh = async () => {
  const values = await fetchValues();
  if (!loggedInRef.current) return;
  dispatch({ type: 'SET_VALUES', payload: values });
};
useEffect(() => {
  refresh();
}, [user]);
        """,
        encoding="utf-8",
    )
    result = run_static_async_publication_review(tmp_path, ["layout.tsx"])
    assert "stale-session-closure-publishes-after-await" not in _roots(result)


def test_equivalent_ownership_guards_and_negative_controls(tmp_path: Path) -> None:
    from main_review.static_async_publication_review import _superseded_request_publication

    def flagged(code: str) -> bool:
        return bool(_superseded_request_publication("controller.js", code))

    def scalar(body: str, capture: str = "const id=++generation;") -> str:
        return "let unused=0,generation=0; async function load(){" + capture + "setLoading(true);await fetchRows();" + body + "}load();load();"

    assert not flagged(scalar("if(id!==generation)return;setRows(rows);"))
    assert not flagged(scalar("if(generation!==id)return;setRows(rows);"))
    assert not flagged(scalar("if(!stopped&&id===generation)setRows(rows);"))
    assert not flagged(scalar("if(id!==generation){return;}setRows(rows);"))
    assert flagged(scalar("setRows(rows);"))
    assert flagged(scalar("if(other!==generation)return;setRows(rows);"))
    assert flagged(scalar("if(id!==generation&&optional)return;setRows(rows);"))
    assert flagged(scalar("if(id===generation)return;setRows(rows);"))
    assert flagged(scalar("if(optional){if(id!==generation)return;}setRows(rows);"))
    assert flagged(scalar("if(optional)if(id!==generation)return;setRows(rows);"))
    assert flagged(scalar("if(id!==generation)return;await fetchMore();setRows(rows);"))
    assert flagged(scalar("if(id!==generation)return;setRows(rows);await fetchMore();setRows(more);"))
    assert flagged(scalar("if(id!==generation)return;++generation;setRows(rows);"))
    assert flagged(scalar('/* if(id!==generation)return; */setRows(rows);'))
    assert flagged(scalar('const msg="if(id!==generation)return;";setRows(rows);'))
    assert flagged(scalar("if(id!==generation)return;setRows(rows);", "let generation=0;const id=++generation;"))
    assert flagged(scalar("if(id!==generation)return;setRows(rows);", "let id; if(optional)id=++generation;"))
    assert flagged(scalar("if(!stopped||id===generation)setRows(rows);"))
    assert flagged(scalar("if(id!==generation)return;setRows(rows);", "const id=++generation;generation=1;"))

    def abort(body: str, retirement: str = "if(current)current.abort();") -> str:
        return "let current=null; async function load(){" + retirement + "current=new AbortController();const local=current;setLoading(true);await fetchRows();" + body + "}load();load();"

    assert not flagged(abort("if(local!==current||local.signal.aborted)return;setRows(rows);"))
    assert not flagged(abort("if(local.signal.aborted)return;setRows(rows);"))
    assert flagged(abort("if(other.signal.aborted)return;setRows(rows);"))
    assert flagged(abort("if(local.signal.aborted)return;setRows(rows);", ""))
    assert flagged(abort("if(local.signal.aborted)return;setRows(rows);", "if(optional)current.abort();"))
    assert flagged(abort("if(local.signal.aborted)return;await fetchMore();setRows(rows);"))
    assert flagged(abort("if(local!==current)return;setRows(rows);await fetchMore();setRows(more);"))

    alternative = "let owner=null; async function load(){owner?.abort();const local=new AbortController();owner=local;setLoading(true);await fetchRows();if(local.signal.aborted)return;setRows(rows);}load();load();"
    assert not flagged(alternative)
    assert flagged(alternative.replace("owner?.abort();", ""))
    assert flagged(alternative.replace("if(local.signal.aborted)return;", "if(other.signal.aborted)return;"))
