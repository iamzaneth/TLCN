"""Check that a semantic table uses the same browser geometry for every row."""

GEOMETRY = """
(table) => {
  const heads = [...table.tHead.rows[0].cells];
  const region = table.parentElement;
  const measure = () => [...table.tBodies[0].rows].flatMap((row) => {
    if (row.cells.length === 1 && row.cells[0].hasAttribute('data-empty')) {
      return [{ empty: true, colspan: row.cells[0].colSpan, expected: heads.length }];
    }
    if (row.cells.length !== heads.length) return [{ columns: row.cells.length, expected: heads.length }];
    return [...row.cells].map((cell, index) => {
      const h = heads[index];
      return {
        dx: Math.abs(h.getBoundingClientRect().x - cell.getBoundingClientRect().x),
        dw: Math.abs(h.getBoundingClientRect().width - cell.getBoundingClientRect().width),
        header: getComputedStyle(h).textAlign, cell: getComputedStyle(cell).textAlign,
        align: h.dataset.align ?? null,
        tabular: getComputedStyle(cell).fontVariantNumeric,
      };
    });
  });
  const original = [region.scrollLeft, region.scrollTop];
  const before = measure();
  const scrollable = region.scrollWidth > region.clientWidth;
  region.scrollLeft = Math.min(249, region.scrollWidth - region.clientWidth);
  region.scrollTop = Math.min(80, region.scrollHeight - region.clientHeight);
  const after = measure();
  const sticky = region.scrollTop > 0 ? heads[0].getBoundingClientRect().top >= region.getBoundingClientRect().top - 1 : true;
  [region.scrollLeft, region.scrollTop] = original;
  return { before, after, sticky, scrollable };
}
"""


async def geometry(region, measured):
    table = region.get_by_role('table')
    await table.wait_for()
    result = await table.evaluate(GEOMETRY)
    assert result['sticky'], result
    size = 0
    error = 0
    for cell in result['before'] + result['after']:
        if cell.get('empty'):
            assert cell['colspan'] == cell['expected'], cell
        else:
            assert 'dx' in cell and max(cell['dx'], cell['dw']) <= 1, cell
            assert cell['header'] == cell['cell'], cell
            if cell['align'] == 'right':
                assert cell['cell'] in ('end', 'right') and 'tabular-nums' in cell['tabular'], cell
            size += 1
            error = max(error, cell['dx'], cell['dw'])
    measured.append(dict(region=await region.get_attribute('aria-label'), checks=size, max_error=error, scrollable=result['scrollable']))

