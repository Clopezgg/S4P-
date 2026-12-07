import { describe,it,expect } from 'vitest'
import { buildSchedule } from '../src/features/projects/signatureScheduleModel'
import type { ProjectTask } from '../src/types/project'
const task = (id:string, plannedStart:string|null, plannedEnd:string|null) => ({id,name:id,plannedStart,plannedEnd} as ProjectTask)
describe('Signature schedule',()=>{
  it('uses only actual valid dates, including a one-day task',()=>{
    const result=buildSchedule([task('A','2026-12-01','2026-12-01'),task('B','2026-12-02','2026-12-04'),task('C',null,null),task('D','2026-02-30','2026-03-01')])
    expect(result?.rows.map(r=>[r.task.id,r.left,r.width])).toEqual([['A',0,25],['B',25,75]])
    expect(result?.undated).toBe(2)
    expect(result?.end).toBe('2026-12-04')
  })
  it('does not fabricate dates when the schedule is empty or inverted',()=>{
    expect(buildSchedule([])).toBeNull()
    expect(buildSchedule([task('A','2026-12-03','2026-12-01')])).toBeNull()
  })
})
