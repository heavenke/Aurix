"""Add opt-in RTSP clock ranges to the pinned FFmpeg demuxer."""
from pathlib import Path


def apply_rtsp_replay(ffmpeg_source: Path) -> None:
    folder = ffmpeg_source / 'libavformat'

    def replace(file, anchor, replacement, marker):
        path = folder / file
        text = path.read_text(encoding='utf-8')
        if marker in text:
            return
        if text.count(anchor) != 1:
            raise RuntimeError(f'Unexpected RTSP source in {file}')
        path.write_text(text.replace(anchor, replacement, 1), encoding='utf-8')

    replace('rtsp.h', '    int initial_pause;',
            '    int initial_pause;\n    int64_t aurora_rtsp_start_ms, aurora_rtsp_end_ms;',
            'int64_t aurora_rtsp_start_ms')
    replace('rtsp.c', 'const AVOption ff_rtsp_options[] = {',
            '''const AVOption ff_rtsp_options[] = {
    { "aurora_rtsp_start_ms", "RTSP archive start in UTC milliseconds", OFFSET(aurora_rtsp_start_ms),
      AV_OPT_TYPE_INT64, { .i64 = 0 }, 0, 253402300799999LL, DEC },
    { "aurora_rtsp_end_ms", "RTSP archive end in UTC milliseconds", OFFSET(aurora_rtsp_end_ms),
      AV_OPT_TYPE_INT64, { .i64 = 0 }, 0, 253402300799999LL, DEC },''',
            '"aurora_rtsp_start_ms"')
    replace('rtspdec.c', '#include "rtsp.h"', '#include <time.h>\n\n#include "rtsp.h"', '#include <time.h>')
    replace('rtspdec.c', 'static int rtsp_read_play(AVFormatContext *s)',
            '''static int aurora_format_rtsp_clock(char *output, size_t size, int64_t millis)
{
    const time_t seconds = millis / 1000;
    struct tm utc;
    if ((int64_t)seconds != millis / 1000 || !gmtime_r(&seconds, &utc))
        return AVERROR(EINVAL);
    if (!strftime(output, size, "%Y%m%dT%H%M%SZ", &utc))
        return AVERROR(EINVAL);
    return 0;
}

static int rtsp_read_play(AVFormatContext *s)''', 'static int aurora_format_rtsp_clock')
    replace('rtspdec.c',
            '''        if (rt->state == RTSP_STATE_PAUSED) {
            cmd[0] = 0;
        } else {''',
            '''        if (rt->state == RTSP_STATE_PAUSED) {
            cmd[0] = 0;
        } else if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms) {
            const int64_t duration_ms = rt->aurora_rtsp_end_ms - rt->aurora_rtsp_start_ms;
            const int64_t offset_ms = av_clip64(rt->seek_timestamp / 1000, 0, duration_ms - 1);
            char start[24], end[24];
            if (aurora_format_rtsp_clock(start, sizeof(start), rt->aurora_rtsp_start_ms + offset_ms) < 0 ||
                aurora_format_rtsp_clock(end, sizeof(end), rt->aurora_rtsp_end_ms) < 0)
                return AVERROR(EINVAL);
            snprintf(cmd, sizeof(cmd), "Range: clock=%s-%s\\r\\n", start, end);
            s->duration = duration_ms * 1000;
        } else {''',
            '"Range: clock=%s-%s')


    replace('rtspdec.c',
            '''    if (!(rt->rtsp_flags & RTSP_FLAG_LISTEN))
        ff_rtsp_send_cmd_async(s, "TEARDOWN", rt->control_uri, NULL);

    ff_rtsp_close_streams(s);''',
            '''    const int archive = rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms;
    if (!(rt->rtsp_flags & RTSP_FLAG_LISTEN) &&
        (!archive || !ff_check_interrupt(&s->interrupt_callback)))
        ff_rtsp_send_cmd_async(s, "TEARDOWN", rt->control_uri, NULL);

    if (archive) {
        // Cancelled playback must not leave the RTSP control socket draining.
        ffurl_shutdown(rt->rtsp_hd, AVIO_FLAG_READ_WRITE);
        if (rt->rtsp_hd_out != rt->rtsp_hd)
            ffurl_shutdown(rt->rtsp_hd_out, AVIO_FLAG_READ_WRITE);
    }
    ff_rtsp_close_streams(s);''', 'Cancelled playback must not leave')
    # Keep the upstream anchor and the previous-cache anchor in one migration.
    rtsp_decoder = folder / 'rtspdec.c'
    if 'Match the RTSP socket deadline to the native retirement budget.' in rtsp_decoder.read_text(encoding='utf-8'):
        replace('rtspdec.c',
                '''        // Match the RTSP socket deadline to the native retirement budget.
        if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms)
            rt->stimeout = rt->stimeout > 0 ? FFMIN(rt->stimeout, 4000000) : 4000000;''',
                '''        // Archive servers can be slow to open the requested time window.
        if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms)
            rt->stimeout = rt->stimeout > 0 ? FFMIN(rt->stimeout, 15000000) : 15000000;''',
                'Archive servers can be slow to open')
    replace('rtspdec.c',
            '''        ret = ff_rtsp_connect(s);
        if (ret)
            return ret;''',
            '''        // Archive servers can be slow to open the requested time window.
        if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms)
            rt->stimeout = rt->stimeout > 0 ? FFMIN(rt->stimeout, 15000000) : 15000000;
        ret = ff_rtsp_connect(s);
        if (ret)
            return ret;''', 'Archive servers can be slow to open')
    replace('rtspdec.c', '    rt->packets++;',
            '''    rt->packets++;
    // Once the first media packet arrives, detect a stalled archive promptly.
    if (rt->packets == 1 && rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms) {
        rt->stimeout = FFMIN(rt->stimeout, 4000000);
        if (rt->rtsp_hd)
            rt->rtsp_hd->rw_timeout = rt->stimeout;
        if (rt->rtsp_hd_out)
            rt->rtsp_hd_out->rw_timeout = rt->stimeout;
    }''', 'Once the first media packet arrives')
    replace('rtsp.c',
            '''    int ret, content_length, line_count, request;
    unsigned char *content;

start:''',
            '''    int ret, content_length, line_count, request;
    unsigned char *content;
    const int64_t archive_deadline =
        method && rt->stimeout > 0 && rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms ?
        av_gettime_relative() + rt->stimeout : 0;

start:''', 'const int64_t archive_deadline')
    replace('rtsp.c',
            '''            ret = ffurl_read_complete(rt->rtsp_hd, &ch, 1);''',
            '''            if (archive_deadline && av_gettime_relative() >= archive_deadline)
                return AVERROR(ETIMEDOUT);
            ret = ffurl_read_complete(rt->rtsp_hd, &ch, 1);''', 'av_gettime_relative() >= archive_deadline')
    replace('rtspdec.c',
            '''        ff_rtsp_send_cmd(s, "PLAY", rt->control_uri, cmd, reply, NULL);
        if (reply->status_code != RTSP_STATUS_OK) {''',
            '''        const int play_result = ff_rtsp_send_cmd(s, "PLAY", rt->control_uri, cmd, reply, NULL);
        if (play_result < 0)
            return play_result;
        if (reply->status_code != RTSP_STATUS_OK) {''', 'const int play_result')

    replace('rtsp.c',
            '''    if ((ret = ff_rtsp_read_reply(s, reply, content_ptr, 0, method) ) < 0)
        return ret;
    attempts++;''',
            '''    ret = ff_rtsp_read_reply(s, reply, content_ptr, 0, method);
    if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms)
        av_log(s, AV_LOG_WARNING, "Aurix RTP control %s status=%d io=%d\\n",
               method, ret < 0 ? 0 : reply->status_code, ret < 0 ? ret : 0);
    if (ret < 0)
        return ret;
    attempts++;''', 'Aurix RTP control')

    replace('rtsp.c',
            '''    int https_tunnel = 0;
    char real_challenge[64] = "";''',
            '''    int https_tunnel = 0;
    unsigned int archive_redirects = 0;
    char real_challenge[64] = "";''', 'unsigned int archive_redirects')
    replace('rtsp.c',
            '''    if (rt->server_type != RTSP_SERVER_SATIP)
        rt->server_type = RTSP_SERVER_RTP;
    for (;;) {
        cmd[0] = 0;''',
            '''    const int describe_archive_redirect = archive_redirects &&
        rt->server_type == RTSP_SERVER_RTP && rt->control_transport == RTSP_MODE_PLAIN;
    if (rt->server_type != RTSP_SERVER_SATIP)
        rt->server_type = RTSP_SERVER_RTP;
    // SDP discovery can start with DESCRIBE on the already selected archive endpoint.
    while (!describe_archive_redirect) {
        cmd[0] = 0;''', 'const int describe_archive_redirect')
    replace('rtsp.c',
            '''    if (reply->status_code >=300 && reply->status_code < 400 && s->iformat) {
        int ret;

        if (!rtsp_url_same_origin''',
            '''    if (reply->status_code >=300 && reply->status_code < 400 && s->iformat) {
        int ret;

        if (rt->aurora_rtsp_end_ms > rt->aurora_rtsp_start_ms && ++archive_redirects > 8) {
            err = AVERROR(ELOOP);
            goto fail2;
        }
        if (!rtsp_url_same_origin''', '++archive_redirects > 8')
