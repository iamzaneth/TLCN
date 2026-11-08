const pollutants: Record<string, { name: string; description: string; source: string }> = {
  pm25: { name: 'Bụi mịn PM2.5', description: 'Hạt bụi có đường kính khí động học không quá 2,5 µm; có thể đi sâu vào phổi và một phần đi vào máu.', source: 'https://www.who.int/news-room/questions-and-answers/item/who-global-air-quality-guidelines' },
  pm10: { name: 'Bụi PM10', description: 'Hạt bụi có đường kính khí động học không quá 10 µm; có thể được hít vào và lắng đọng trong hệ hô hấp.', source: 'https://www.who.int/news-room/questions-and-answers/item/who-global-air-quality-guidelines' },
  no2: { name: 'Nitơ điôxít (NO₂)', description: 'Khí sinh ra chủ yếu từ quá trình đốt nhiên liệu; có thể kích ứng đường thở và làm nặng thêm bệnh hô hấp.', source: 'https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants' },
  so2: { name: 'Lưu huỳnh điôxít (SO₂)', description: 'Khí thường phát sinh khi đốt nhiên liệu hóa thạch chứa lưu huỳnh và trong một số hoạt động công nghiệp; có thể ảnh hưởng hệ hô hấp.', source: 'https://www.who.int/news-room/fact-sheets/detail/ambient-%28outdoor%29-air-quality-and-health' },
  co: { name: 'Cacbon monoxit (CO)', description: 'Khí không màu, không mùi sinh ra do đốt cháy không hoàn toàn nhiên liệu chứa cacbon; nồng độ cao làm giảm khả năng vận chuyển oxy của máu.', source: 'https://www.who.int/news-room/fact-sheets/detail/ambient-%28outdoor%29-air-quality-and-health' },
  o3: { name: 'Ôzôn tầng mặt đất (O₃)', description: 'Chất ô nhiễm thứ cấp hình thành khi các khí tiền chất phản ứng dưới ánh nắng; khác với tầng ôzôn bảo vệ ở khí quyển cao.', source: 'https://www.who.int/news-room/fact-sheets/detail/ambient-%28outdoor%29-air-quality-and-health' },
}

export function PollutantHelp({ pollutant }: { pollutant: string }) {
  const item = pollutants[pollutant.toLowerCase()]
  if (!item) return null
  return <details className="inline-block align-middle text-left">
    <summary className="inline-flex min-h-7 min-w-7 cursor-pointer items-center justify-center rounded-full text-accent" aria-label={`Giải thích ${item.name}`} title={`Giải thích ${item.name}`}>ⓘ</summary>
    <div className="absolute z-[800] mt-1 max-w-xs rounded-lg border border-border bg-surface p-3 text-xs font-normal shadow-card">
      <strong className="text-heading">{item.name}</strong><p className="mt-1 leading-relaxed">{item.description}</p>
      <a className="mt-2 inline-block text-accent underline" href={item.source} target="_blank" rel="noreferrer">Nguồn: WHO ↗</a>
      <p className="mt-1 text-muted">Thông tin tham khảo chung, không thay thế tư vấn y tế.</p>
    </div>
  </details>
}
