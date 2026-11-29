import test from 'node:test'
import assert from 'node:assert/strict'
import { matchCsvStation } from '../src/features/live/stationCsvMatch.ts'

const station = (name) => ({ station_name: name, source_station_key: name, location_label: name })

test('confirmed Live station IDs find their historical CSV across catalog naming variants', () => {
  const catalog = [
    station('hanoi,-vietnam-air-quality'),
    station('da nang'),
    station('viet-tri, vietnam-air-quality'),
    station('united-nations international school of hanoi, vietnam-air-quality'),
    station('thừa-thiên huế_83 hùng vương, vietnam-air-quality'),
  ]
  for (const [id, expected] of [
    ['1583', catalog[0]], ['1584', catalog[1]], ['5506', catalog[2]],
    ['8688', catalog[3]], ['12488', catalog[4]],
  ]) assert.equal(matchCsvStation(catalog, id, ''), expected, id)
  assert.equal(matchCsvStation(catalog, '8688', 'United Nations International School of Hanoi, Vietnam (Trường Quốc tế Liên Hợp Quốc Hà Nội)'), catalog[3])
})

test('other Live stations do not inherit a different station’s CSV', () => {
  const catalog = [station('hanoi,-vietnam-air-quality'), station('hà-nội_mầm non kim liên, vietnam-air-quality')]
  assert.equal(matchCsvStation(catalog, '8641', 'Hanoi US Embassy, Vietnam'), null)
  assert.equal(matchCsvStation([catalog[0], catalog[0]], '1583', 'Hanoi, Vietnam'), null)
})
