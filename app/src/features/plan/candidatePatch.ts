import type { EventEdit } from './planEdits';
import type { CandidatePick, CandidateView } from './viewModel';

/**
 * 사용자가 후보 하나를 골랐을 때 일정에 덮어쓸 값을 만든다. (순수 계산)
 * 앱이 후보를 대신 고르지 않는다. 사용자가 확인해 누른 값만 저장한다.
 * 저장은 기존 일정 수정(날짜·시간·장소·진료과·검사명)과 같은 곳을 쓴다.
 * 시간 후보는 시작 시각만 받는다. (후보에는 끝 시각이 없다)
 */
export function patchFromCandidate(pick: CandidatePick, candidate: CandidateView): EventEdit | null {
  if (!pick || !candidate.selectable || !candidate.value) return null;
  if (pick.kind === 'date') return { dateKey: candidate.value };
  if (pick.kind === 'time') return { times: [{ index: pick.index, start: candidate.value, end: null }] };
  if (pick.kind === 'detail') return { details: { [pick.key]: candidate.value } };
  return { location: candidate.value };
}
