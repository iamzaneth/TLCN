import assert from 'node:assert/strict'
import test from 'node:test'
import { AQI_BANDS, MISSING_AQI_COLOR, aqiBand } from '../src/shared/aqiPalette.ts'
import { aqiLevel, getMapColorScale } from '../src/features/geography/mapColorScale.ts'
import { proxyAqiColor } from '../src/features/live/provinceModel.ts'

test('Decision 1459 Table 1 colors and text contrast are shared by map and location encodings', () => {
  const backgrounds = ['#00e400', '#ffff00', '#ff7e00', '#ff0000', '#8f3f97', '#7e0023']
  assert.deepEqual(AQI_BANDS.map(band => band.background), backgrounds)
  assert.deepEqual(getMapColorScale('aqi').colors, backgrounds)
  for (const [i, value] of [0, 51, 101, 151, 201, 301].entries()) {
    assert.equal(aqiLevel(value).color, backgrounds[i])
    assert.equal(proxyAqiColor(value), backgrounds[i])
  }
  for (const { foreground, background } of [...AQI_BANDS, MISSING_AQI_COLOR]) {
    const [dark, light] = [foreground, background].map(luminance).sort((a, b) => a - b)
    assert.ok((light + .05) / (dark + .05) >= 4.5, `${foreground} over ${background}`)
  }
})

test('AQI bands keep continuous thresholds and preserve true zero, extremes and missing values', () => {
  const cutoffs = [50, 100, 150, 200, 300]
  for (const [i, cutoff] of cutoffs.entries()) {
    assert.equal(aqiBand(cutoff), AQI_BANDS[i])
    assert.equal(aqiBand(cutoff + .01), AQI_BANDS[i + 1])
  }
  assert.equal(aqiBand(0), AQI_BANDS[0])
  assert.equal(aqiBand(500), AQI_BANDS.at(-1))
  assert.equal(aqiBand(501), AQI_BANDS.at(-1))
  for (const invalid of [null, undefined, -1, NaN, Infinity, -Infinity]) {
    assert.equal(aqiBand(invalid), null)
    assert.equal(proxyAqiColor(invalid), MISSING_AQI_COLOR.background)
  }
})

function luminance(hex) {
  return hex.slice(1).match(/../g).map(c => parseInt(c, 16) / 255)
    .map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4)
    .reduce((sum, channel, index) => sum + channel * [.2126, .7152, .0722][index], 0)
}
