"""Preserve the first RTP MPEG-TS packets and bound retained probe memory."""
from pathlib import Path


def apply_rtp_mpegts_buffers(ffmpeg: Path, mpv: Path) -> None:
    def replace(path, anchor, replacement, marker):
        text = path.read_text(encoding='utf-8')
        if marker in text:
            return
        if text.count(anchor) != 1:
            raise RuntimeError(f'Unexpected MPEG-TS buffer source in {path}')
        path.write_text(text.replace(anchor, replacement, 1), encoding='utf-8')

    mpegts = ffmpeg / 'libavformat/mpegts.c'
    replace(mpegts, '    int max_packet_size;',
            '    int max_packet_size;\n    int compact_rtp_pes;',
            'int compact_rtp_pes;')
    replace(mpegts, '    /* no stream case, currently used by RTP */',
            '    /* no stream case, currently used by RTP */\n    ts->compact_rtp_pes = 1;',
            'ts->compact_rtp_pes = 1;')
    replace(mpegts,
            '''    av_packet_unref(pkt);

    pkt->buf  = pes->buffer;
    pkt->data = pes->buffer->data;
    pkt->size = pes->data_index;''',
            '''    av_packet_unref(pkt);

    // The RTP parser can assemble an unbounded-length PES in a 2 MB pool slot.
    // Copy small payloads before returning a packet that a demux cache can retain.
    const size_t payload_bytes = (size_t)pes->data_index + AV_INPUT_BUFFER_PADDING_SIZE;
    if (pes->ts->compact_rtp_pes && pes->buffer->size / 2 > payload_bytes) {
        AVBufferRef *compact = av_buffer_alloc(payload_bytes);
        if (!compact)
            return AVERROR(ENOMEM);
        memcpy(compact->data, pes->buffer->data, pes->data_index);
        av_buffer_unref(&pes->buffer);
        pes->buffer = compact;
    }

    pkt->buf  = pes->buffer;
    pkt->data = pes->buffer->data;
    pkt->size = pes->data_index;''',
            'The RTP parser can assemble an unbounded-length PES')

    replace(mpv / 'demux/packet.c', '        size += ROUND_ALLOC(dp->len);',
            '''        // A small packet can retain a much larger libavformat buffer.
        size_t backing = dp->avpacket->buf ? dp->avpacket->buf->size : 0;
        size += ROUND_ALLOC(MPMAX((size_t)dp->len, backing));''',
            'A small packet can retain a much larger libavformat buffer')

    rtsp = ffmpeg / 'libavformat/rtsp.c'
    replace(ffmpeg / 'libavformat/rtpdec.c', '        if (seq == s->max_seq + 1) {',
            '        if (seq == (uint16_t)(s->max_seq + 1)) {', 'seq == (uint16_t)(s->max_seq + 1)')
    replace(ffmpeg / 'libavformat/rtsp.h', '    uint8_t* recvbuf;',
            '    uint8_t* recvbuf;\n    int initial_rtp_packet_size;', 'int initial_rtp_packet_size;')
    replace(rtsp, '    len = read_packet(s, &rtsp_st, first_queue_st, wait_end);',
            '''    if (rt->initial_rtp_packet_size) {
        rtsp_st = rt->rtsp_streams[0];
        len = rt->initial_rtp_packet_size;
        rt->initial_rtp_packet_size = 0;
    } else {
        len = read_packet(s, &rtsp_st, first_queue_st, wait_end);
    }''',
            'if (rt->initial_rtp_packet_size)')
    replace(rtsp, 'static int sdp_read_header(AVFormatContext *s)\n{',
            'static int sdp_read_header_with_rtp(AVFormatContext *s, URLContext **opened_rtp)\n{',
            'static int sdp_read_header_with_rtp')
    replace(rtsp, '''    if (err) goto fail;

    /* open each RTP stream */''',
            '''    if (err) goto fail;
    if (opened_rtp && *opened_rtp && rt->nb_rtsp_streams != 1) {
        err = AVERROR_INVALIDDATA;
        goto fail;
    }

    /* open each RTP stream */''',
            'opened_rtp && *opened_rtp && rt->nb_rtsp_streams != 1')
    replace(rtsp, '''        if (!(rt->rtsp_flags & RTSP_FLAG_CUSTOM_IO)) {
            AVDictionary *opts = map_to_opts(rt);
            char buf[MAX_URL_SIZE];''',
            '''        if (opened_rtp && *opened_rtp) {
            rtsp_st->rtp_handle = *opened_rtp;
            *opened_rtp = NULL;
        } else if (!(rt->rtsp_flags & RTSP_FLAG_CUSTOM_IO)) {
            AVDictionary *opts = map_to_opts(rt);
            char buf[MAX_URL_SIZE];''',
            'rtsp_st->rtp_handle = *opened_rtp;')
    replace(rtsp, 'static int sdp_read_close(AVFormatContext *s)\n{',
            '''static int sdp_read_header(AVFormatContext *s)
{
    return sdp_read_header_with_rtp(s, NULL);
}

static int sdp_read_close(AVFormatContext *s)
{''',
            'return sdp_read_header_with_rtp(s, NULL);')
    replace(rtsp, '''    URLContext* in = NULL;
    int payload_type;''',
            '''    URLContext* in = NULL;
    uint8_t *initial_packet = NULL;
    int first_size, keep_socket;
    int payload_type;''',
            'uint8_t *initial_packet = NULL;')
    replace(rtsp, '''    getsockname(ffurl_get_file_handle(in), (struct sockaddr*) &addr, &addrlen);
    ffurl_closep(&in);

    par = avcodec_parameters_alloc();''',
            '''    first_size = ret;
    getsockname(ffurl_get_file_handle(in), (struct sockaddr*) &addr, &addrlen);

    par = avcodec_parameters_alloc();''',
            'first_size = ret;')
    replace(rtsp, '''    if (par->codec_type != AVMEDIA_TYPE_DATA) {
        av_log(s, AV_LOG_WARNING, "Guessing on RTP content - if not received "''',
            '''    keep_socket = par->codec_id == AV_CODEC_ID_MPEG2TS &&
                  !(rt->rtsp_flags & RTSP_FLAG_CUSTOM_IO);
    if (!keep_socket)
        ffurl_closep(&in);
    if (par->codec_type != AVMEDIA_TYPE_DATA) {
        av_log(s, AV_LOG_WARNING, "Guessing on RTP content - if not received "''',
            'keep_socket = par->codec_id == AV_CODEC_ID_MPEG2TS')
    replace(rtsp, '''    /* if sdp_read_header() fails then following ff_network_close() cancels out */
    /* ff_network_init() at the start of this function. Otherwise it cancels out */
    /* ff_network_init() inside sdp_read_header() */
    ff_network_close();

    rt->media_type_mask = (1 << (AVMEDIA_TYPE_SUBTITLE+1)) - 1;

    ret = sdp_read_header(s);
    s->pb = NULL;
    av_bprint_finalize(&sdp, NULL);
    return ret;''',
            '''    if (keep_socket) {
        initial_packet = av_malloc(RECVBUF_SIZE);
        if (!initial_packet) {
            s->pb = NULL;
            goto fail_nobuf;
        }
        memcpy(initial_packet, recvbuf, first_size);
    }

    rt->media_type_mask = (1 << (AVMEDIA_TYPE_SUBTITLE+1)) - 1;

    /* Keep the original membership and replay the packet that identified MP2T.
     * Rejoining can discard queued PAT/PMT and the decoder's random-access unit. */
    ret = sdp_read_header_with_rtp(s, keep_socket ? &in : NULL);
    if (ret >= 0 && initial_packet) {
        RTPDemuxContext *rtp = rt->rtsp_streams[0]->transport_priv;
        /* Use the header already seen on this socket to seed RTP probation;
         * validate and decode the same packet through the ordinary parser. */
        rtp->statistics.max_seq = (uint16_t)(AV_RB16(initial_packet + 2) - 1);
        rt->recvbuf = initial_packet;
        rt->initial_rtp_packet_size = first_size;
        initial_packet = NULL;
        av_log(s, AV_LOG_DEBUG, "RTP MPEG-TS retained first receive socket\\n");
    }
    av_free(initial_packet);
    ffurl_closep(&in);
    ff_network_close();
    s->pb = NULL;
    av_bprint_finalize(&sdp, NULL);
    return ret;''',
            'RTP MPEG-TS retained first receive socket')

    demux = ffmpeg / 'libavformat/demux.c'
    replace(demux, 'int avformat_find_stream_info(AVFormatContext *ic, AVDictionary **options)',
            '''/* A TS programme can advertise HEVC before the next random-access unit.
 * An advancing audio clock is not evidence that the video track is ready. */
static int rtp_video_parameters_pending(const AVFormatContext *ic)
{
    int pending = 0;
    for (unsigned i = 0; i < ic->nb_streams; i++) {
        const AVStream *st = ic->streams[i];
        const AVCodecContext *codec = cffstream(st)->avctx;
        if (st->codecpar->codec_type != AVMEDIA_TYPE_VIDEO) {
            /* An RTP TS stream may still be waiting on its initial PAT/PMT. */
            pending |= st->codecpar->codec_id == AV_CODEC_ID_NONE &&
                       st->codecpar->codec_type == AVMEDIA_TYPE_UNKNOWN;
            continue;
        }
        const int needs_headers = st->codecpar->codec_id == AV_CODEC_ID_HEVC ||
                                  st->codecpar->codec_id == AV_CODEC_ID_H264;
        if (has_codec_parameters(st, NULL) && (!needs_headers || codec->extradata_size > 0))
            return 0;
        pending |= needs_headers;
    }
    return pending;
}

int avformat_find_stream_info(AVFormatContext *ic, AVDictionary **options)''',
            'static int rtp_video_parameters_pending')
    replace(demux, '''    int eof_reached = 0;

    flush_codecs = probesize > 0;''',
            '''    int eof_reached = 0;
    const int64_t rtp_video_deadline = !strcmp(ic->iformat->name, "rtp") ?
        av_gettime_relative() + 5 * AV_TIME_BASE : 0;

    flush_codecs = probesize > 0;''',
            'const int64_t rtp_video_deadline')
    replace(demux, '''        /* We did not get all the codec info, but we read too much data. */
        if (read_size >= probesize) {''',
            '''        // Keep the same RTP session open until video headers arrive,
        // within one bounded initial read. Leave FCC, RTSP and other inputs alone.
        const int waiting_for_rtp_video = rtp_video_deadline && read_size < 16 * 1024 * 1024 &&
            av_gettime_relative() < rtp_video_deadline && rtp_video_parameters_pending(ic);
        /* We did not get all the codec info, but we read too much data. */
        if (read_size >= probesize && !waiting_for_rtp_video) {''',
            'const int waiting_for_rtp_video')
    replace(demux, '''            if (t >= limit) {
                av_log(ic, AV_LOG_VERBOSE, "max_analyze_duration''',
            '''            if (t >= limit && !waiting_for_rtp_video) {
                av_log(ic, AV_LOG_VERBOSE, "max_analyze_duration''',
            'if (t >= limit && !waiting_for_rtp_video)')
