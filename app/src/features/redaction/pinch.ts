/** 두 손가락 확대에 쓰는 계산. 화면과 따로 두어 테스트할 수 있게 한다. */

export function clampZoom(zoom: number, min: number, max: number) {
    return Math.max(min, Math.min(max, zoom));
}

/** 두 손가락 사이가 처음 거리에서 얼마나 벌어졌는지에 비례해 배율을 정한다. */
export function pinchZoom(startZoom: number, startDistance: number, distance: number, min: number, max: number) {
    if (startDistance <= 0) return clampZoom(startZoom, min, max);
    return clampZoom(startZoom * (distance / startDistance), min, max);
}

/** 사진 위의 한 점(fraction: 0~1)이 화면의 viewportPos 자리에 오도록 하는 스크롤 위치. */
export function pinchOffset(fraction: number, contentSize: number, viewportPos: number) {
    return fraction * contentSize - viewportPos;
}

export function clampOffset(offset: number, contentSize: number, viewportSize: number) {
    return Math.max(0, Math.min(offset, Math.max(0, contentSize - viewportSize)));
}
