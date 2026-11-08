"""Rule-based interpretation of source-reported live AQI."""

WAQI_SCALE_URL = 'https://aqicn.org/scale/'


def assess(location):
    value = location.overall_aqi
    fresh = location.freshness.status == 'fresh'
    valid = location.validation_status in {'valid', 'partial'} and value is not None and value >= 0
    base = dict(source=location.source, observed_at_utc=location.observed_at_utc,
                collected_at_utc=location.collected_at_utc, freshness=location.freshness.status,
                aqi=value, scale=location.aqi_scheme, category=None, summary=None,
                health_guidance=None, dominant_pollutant=None, caveat=None)
    if not valid:
        base['caveat'] = 'Không có AQI hợp lệ để diễn giải.'
        return base
    if not fresh:
        base['caveat'] = 'Số liệu đã cũ hoặc chưa xác định độ mới; không thể xem là đánh giá hiện trạng.'
        return base
    if location.source != 'waqi':
        base['caveat'] = 'API Ninjas chưa cung cấp metadata thang phân loại sức khỏe trong bản ghi; AQI được giữ nguyên theo nguồn và không gán mức nguy cơ.'
        return base
    base['scale'] = 'WAQI / US EPA 2016'
    base['scale_reference'] = WAQI_SCALE_URL
    value = float(value)
    if value <= 50:
        category, summary, guidance = 'Tốt', 'Chất lượng không khí ở mức tốt theo thang WAQI.', 'Không có khuyến nghị hạn chế hoạt động ngoài trời theo mức AQI này.'
    elif value <= 100:
        category, summary, guidance = 'Trung bình', 'Chất lượng không khí ở mức trung bình theo thang WAQI.', 'Người nhạy cảm có thể cân nhắc giảm hoạt động gắng sức kéo dài ngoài trời nếu thấy khó chịu.'
    elif value <= 150:
        category, summary, guidance = 'Không tốt cho nhóm nhạy cảm', 'Nhóm nhạy cảm có thể bị ảnh hưởng; người khác ít có khả năng bị ảnh hưởng ở mức này.', 'Trẻ em, người lớn hoạt động ngoài trời và người có bệnh hô hấp nên hạn chế gắng sức kéo dài ngoài trời.'
    elif value <= 200:
        category, summary, guidance = 'Không tốt', 'Một số người có thể bắt đầu chịu ảnh hưởng; nhóm nhạy cảm có thể bị ảnh hưởng rõ hơn.', 'Nhóm nhạy cảm nên tránh gắng sức kéo dài ngoài trời; những người khác nên hạn chế hoạt động gắng sức kéo dài.'
    elif value <= 300:
        category, summary, guidance = 'Rất không tốt', 'Nguy cơ ảnh hưởng sức khỏe tăng đối với mọi người, đặc biệt nhóm nhạy cảm.', 'Mọi người nên hạn chế hoạt động ngoài trời kéo dài; nhóm nhạy cảm nên tránh hoạt động gắng sức ngoài trời.'
    else:
        category, summary, guidance = 'Nguy hại', 'Cảnh báo sức khỏe áp dụng cho toàn bộ dân số theo thang WAQI.', 'Mọi người nên tránh hoạt động ngoài trời; nhóm nhạy cảm cần đặc biệt thận trọng.'
    base.update(category=category, summary=summary, health_guidance=guidance,
                dominant_pollutant=location.dominant_pollutant)
    if location.validation_status == 'partial':
        base['caveat'] = 'Một phần số đo thành phần bị thiếu hoặc không hợp lệ; nhận xét chỉ dựa trên AQI tổng do WAQI cung cấp.'
    return base
