/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Opt-in HDR10+ compatibility for a decoder which rejects ST 2094-40 SEI.
 * CBS owns RBSP/EBSP parsing and serialization. VCL and other SEI stay intact.
 */
#include "cbs.h"
#include "cbs_h265.h"
#include "cbs_sei.h"

typedef struct AuroraHdr10PlusFilter {
    CodedBitstreamContext *cbs;
    CodedBitstreamFragment fragment;
    int initialized;
    int reported;
    int decision;
} AuroraHdr10PlusFilter;

static int aurora_is_hdr10plus(const SEIRawMessage *message)
{
    if (message->payload_type != SEI_TYPE_USER_DATA_REGISTERED_ITU_T_T35 || !message->payload)
        return 0;
    const SEIRawUserDataRegistered *t35 = message->payload;
    const uint8_t header[] = { 0x00, 0x3c, 0x00, 0x01, 0x04 };
    return t35->itu_t_t35_country_code == 0xb5 && t35->data &&
           t35->data_length >= sizeof(header) + 1 &&
           !memcmp(t35->data, header, sizeof(header)) && t35->data[5] <= 1;
}

static int aurora_remove_hdr10plus(CodedBitstreamFragment *fragment)
{
    int removed = 0;
    for (int i = fragment->nb_units - 1; i >= 0; i--) {
        CodedBitstreamUnit *unit = &fragment->units[i];
        if ((unit->type != HEVC_NAL_SEI_PREFIX && unit->type != HEVC_NAL_SEI_SUFFIX) || !unit->content)
            continue;
        H265RawSEI *sei = unit->content;
        SEIRawMessageList *list = &sei->message_list;
        int before = list->nb_messages;
        for (int j = list->nb_messages - 1; j >= 0; j--) {
            if (aurora_is_hdr10plus(&list->messages[j])) {
                ff_cbs_sei_delete_message(list, j);
                removed++;
            }
        }
        if (before && !list->nb_messages)
            ff_cbs_delete_unit(fragment, i);
    }
    return removed;
}

static void aurora_hdr10plus_filter_close(AuroraHdr10PlusFilter *filter)
{
    ff_cbs_fragment_free(&filter->fragment);
    ff_cbs_close(&filter->cbs);
    filter->initialized = filter->reported = filter->decision = 0;
}

static void aurora_hdr10plus_filter_packet(AuroraHdr10PlusFilter *filter, void *log_ctx, AVPacket *packet)
{
    static const CodedBitstreamUnitType parsed_types[] = { HEVC_NAL_SEI_PREFIX, HEVC_NAL_SEI_SUFFIX };
    AVPacket *rewritten = NULL;
    int removed;
    if (!packet->data || packet->size <= 0 ||
        av_packet_side_data_get(packet->side_data, packet->side_data_elems, AV_PKT_DATA_ENCRYPTION_INFO))
        return;
    if (!filter->initialized) {
        filter->initialized = 1;
        if (ff_cbs_init(&filter->cbs, AV_CODEC_ID_HEVC, log_ctx) < 0) {
            ff_cbs_close(&filter->cbs);
            return;
        }
        filter->cbs->decompose_unit_types = parsed_types;
        filter->cbs->nb_decompose_unit_types = FF_ARRAY_ELEMS(parsed_types);
    }
    if (!filter->cbs)
        return;
    if (ff_cbs_read_packet(filter->cbs, &filter->fragment, packet) < 0)
        goto unchanged;
    removed = aurora_remove_hdr10plus(&filter->fragment);
    // An empty packet can signal EOS to MediaCodec. Never manufacture one.
    if (!removed || !filter->fragment.nb_units)
        goto unchanged;
    rewritten = av_packet_alloc();
    if (!rewritten || av_packet_ref(rewritten, packet) < 0)
        goto unchanged;
    if (ff_cbs_write_packet(filter->cbs, rewritten, &filter->fragment) < 0)
        goto unchanged;
    av_packet_unref(packet);
    av_packet_move_ref(packet, rewritten);
    if (!filter->reported) {
        av_log(log_ctx, AV_LOG_INFO, "HDR10+ compatibility: removed dynamic metadata, retaining HEVC HDR10 base.\n");
        filter->reported = 1;
    }
unchanged:
    av_packet_free(&rewritten);
    ff_cbs_fragment_reset(&filter->fragment);
}

/* The selected component's public profile declaration is queried once. Unknown
 * declarations never prove that HDR10+ is unsupported. No model/firmware list. */
extern int aurora_mpv_android_hdr10plus_support(const char *) __attribute__((weak));
extern void aurora_mpv_android_hdr10plus_fallback(int64_t, int64_t) __attribute__((weak));

static int aurora_hdr10plus_has_marker(const AVPacket *packet)
{
    static const uint8_t signature[] = {0xb5, 0x00, 0x3c, 0x00, 0x01, 0x04};
    for (size_t i = 0; i + sizeof(signature) < (size_t)packet->size; i++)
        if (packet->data[i] == 0xb5 && !memcmp(packet->data + i, signature, sizeof(signature)) &&
            packet->data[i + sizeof(signature)] <= 1)
            return 1;
    return 0;
}

static void aurora_hdr10plus_compat_packet(AuroraHdr10PlusFilter *filter, void *log_ctx,
    const char *codec, int64_t client, int64_t epoch, AVPacket *packet)
{
    if (filter->decision == 1 || !packet->data || packet->size <= 0 ||
        av_packet_side_data_get(packet->side_data, packet->side_data_elems, AV_PKT_DATA_ENCRYPTION_INFO) ||
        !aurora_hdr10plus_has_marker(packet))
        return;
    if (!filter->decision) {
        int supported = codec && aurora_mpv_android_hdr10plus_support ?
            aurora_mpv_android_hdr10plus_support(codec) : -1;
        filter->decision = supported == 0 ? 2 : 1;
    }
    if (filter->decision != 2)
        return;
    int reported = filter->reported;
    aurora_hdr10plus_filter_packet(filter, log_ctx, packet);
    if (!reported && filter->reported && aurora_mpv_android_hdr10plus_fallback)
        aurora_mpv_android_hdr10plus_fallback(client, epoch);
}
