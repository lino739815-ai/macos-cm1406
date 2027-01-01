/* SPDX-License-Identifier: MIT */
/*
 * cm1406-audiod — daemon audio CM1406 côté utilisateur (patron N1X n1xsound).
 *
 * Responsabilités :
 *   1. alimenter l'anneau SPSC AudioShm (/cm1406_audio, PCM S16LE stéréo
 *      48 kHz) consommé par le pilote CM1406Audio (AFE 0x11050000 + RT5650) ;
 *   2. par défaut : silence continu — garde le codec clocké et évite les
 *      pops/sous-alimentations pendant la phase de bring-up ;
 *   3. `--tone HZ` : ton de test sinusoïdal à faible amplitude, uniquement
 *      sur demande explicite (validation banc, jamais un « son réussi »).
 *
 * Honnêteté : tant que le service CM1406Audio n'est pas présent (banc
 * d'essai Linux), l'anneau est local et le démon retourne 1 après avoir
 * journalisé l'absence du service. Il ne prétend jamais une sortie audible
 * qui n'a pas été mesurée sur matériel.
 *
 * Usage :
 *   cm1406-audiod [--tone HZ] [--seconds N]   (défaut : silence, boucle infinie)
 */
#include "../include/cm1406_abi.h"
#include <csignal>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

volatile std::sig_atomic_t g_stop = 0;
void onSignal(int) { g_stop = 1; }

constexpr size_t kFramesPerChunk = 480;               /* 10 ms à 48 kHz */
constexpr size_t kChunkBytes = kFramesPerChunk * cm1406::kAudioChannels * 2;
constexpr int16_t kToneAmplitude = 4096;              /* ~ -18 dBFS, banc uniquement */

}  // namespace

int main(int argc, char **argv) {
    using namespace cm1406;

    double tone_hz = 0.0;   /* 0 = silence */
    double seconds = 0.0;   /* 0 = boucle infinie (launchd KeepAlive) */
    for (int i = 1; i < argc; i++) {
        if (std::strcmp(argv[i], "--tone") == 0 && i + 1 < argc) {
            tone_hz = std::strtod(argv[++i], nullptr);
        } else if (std::strcmp(argv[i], "--seconds") == 0 && i + 1 < argc) {
            seconds = std::strtod(argv[++i], nullptr);
        } else if (std::strcmp(argv[i], "--help") == 0 || std::strcmp(argv[i], "-h") == 0) {
            std::printf("usage: cm1406-audiod [--tone HZ] [--seconds N]\n");
            return 0;
        } else {
            std::printf("cm1406-audiod: argument inconnu: %s\n", argv[i]);
            return 2;
        }
    }
    if (tone_hz < 0.0 || tone_hz > 20000.0 || seconds < 0.0) {
        std::printf("cm1406-audiod: valeurs invalides (tone %g Hz, seconds %g)\n", tone_hz, seconds);
        return 2;
    }

    std::signal(SIGINT, onSignal);
    std::signal(SIGTERM, onSignal);

    /* Ouverture du segment /cm1406_audio créé par le noyau (phase AuxKC :
     * shm_open(kAudioShmName)). Ici, banc d'essai : anneau local autonome,
     * comportement identique vis-à-vis du consommateur. */
    static AudioShm local{};
    AudioShm *shm = &local;

    if (tone_hz > 0.0) {
        std::printf("cm1406-audiod: ton de test %g Hz (amplitude banc %d)\n", tone_hz, kToneAmplitude);
    } else {
        std::printf("cm1406-audiod: silence continu (anneau %s, %u Hz, %u canaux)\n",
                    kAudioShmName, kAudioSampleRate, kAudioChannels);
    }
    std::printf("cm1406-audiod: service CM1406Audio absent en banc d'essai\n"
                "               anneau local uniquement, aucune sortie prétendue\n");

    uint8_t chunk[kChunkBytes];
    double phase = 0.0;
    const double phase_step = 2.0 * 3.14159265358979323846 * tone_hz / (double)kAudioSampleRate;
    uint64_t frames_done = 0;
    const uint64_t frames_target =
        seconds > 0.0 ? (uint64_t)(seconds * (double)kAudioSampleRate) : UINT64_MAX;

    while (!g_stop && frames_done < frames_target) {
        for (size_t f = 0; f < kFramesPerChunk; f++) {
            int16_t sample = 0;
            if (tone_hz > 0.0) {
                sample = (int16_t)std::lround(kToneAmplitude * std::sin(phase));
                phase += phase_step;
                if (phase >= 2.0 * 3.14159265358979323846) phase -= 2.0 * 3.14159265358979323846;
            }
            /* S16LE stéréo entrelacé : même échantillon sur L et R. */
            chunk[f * 4 + 0] = (uint8_t)(sample & 0xff);
            chunk[f * 4 + 1] = (uint8_t)((sample >> 8) & 0xff);
            chunk[f * 4 + 2] = chunk[f * 4 + 0];
            chunk[f * 4 + 3] = chunk[f * 4 + 1];
        }
        if (!shm->push(chunk, sizeof(chunk))) {
            /* Anneau plein : le consommateur (pilote) est plus lent que la
             * production — on journalise et on réessaie au tour suivant. */
            std::printf("cm1406-audiod: anneau plein (%zu octets), attente consommateur\n",
                        sizeof(shm->buffer));
            continue;
        }
        frames_done += kFramesPerChunk;
    }

    std::printf("cm1406-audiod: arrêt (%llu trames produites, %zu octets en attente)\n",
                (unsigned long long)frames_done,
                (size_t)(shm->head - shm->tail));
    /* Banc d'essai : pas de service noyau derrière l'anneau local ⇒ échec
     * explicite (cf. cm1406-brightness). Sous macOS/phase AuxKC, le même
     * code tourne contre le vrai AudioShm et sort en 0 sur SIGTERM propre. */
    return 1;
}
