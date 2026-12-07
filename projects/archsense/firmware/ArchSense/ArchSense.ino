#include <WiFi.h>

#if __has_include("secrets.h")
#include "secrets.h"
#endif

namespace {
constexpr int kMuxPins[] = {18, 27, 26, 33};
constexpr int kAnalogPin = 34;
constexpr int kFirstChannel = 9;
constexpr int kSensorCount = 7;
constexpr unsigned long kSamplePeriodMs = 100;

// Zero-based indices preserve the grouping used by the original sketch.
// Verify the grouping against the physical wiring before interpreting data.
constexpr int kMidfoot[] = {2, 6};

#ifdef ARCHSENSE_AP_PASSWORD
WiFiServer server(80);
bool wifiReady = false;
#endif

double sumMidfoot = 0;
double sumTotal = 0;
double sumRatio = 0;
float peakRatio = 0;
unsigned long loadedSamples = 0;

void selectChannel(int channel) {
  for (int bit = 0; bit < 4; ++bit) {
    digitalWrite(kMuxPins[bit], (channel >> bit) & 1);
  }
}

float calibrate(int raw) {
  if (raw < 1000) return 0;

  const float x = raw;
  // Preserve the original coefficients. A chained comparison in C++
  // would always select the first polynomial after the cutoff.
  const float value = raw < 3630
      ? ((1.321149e-07f * x - 7.528695e-04f) * x + 1.473606f) * x - 699.3088f
      : ((2.254334e-04f * x - 2.560372f) * x + 9693.941f) * x - 12233340.0f;
  return value > 0 ? value : 0;
}

void writeMetrics(Print& output, float ratio) {
  output.print("SAI:");
  output.print(ratio, 3);
  output.print(",MeanDA:");
  output.print(loadedSamples ? sumRatio / loadedSamples : 0.0, 3);
  output.print(",PeakDA:");
  output.print(peakRatio, 3);
  output.print(",CDAI:");
  output.print(sumTotal > 0 ? sumMidfoot / sumTotal : 0.0, 3);
  output.print(",CMF:");
  output.println(sumMidfoot);
}

#ifdef ARCHSENSE_AP_PASSWORD
void serveMetrics(float ratio) {
  WiFiClient client = server.available();
  if (!client) return;

  client.setTimeout(25);
  const String request = client.readStringUntil('\r');
  const bool isData = request.startsWith("GET /data ");
  client.println(isData ? "HTTP/1.1 200 OK" : "HTTP/1.1 404 Not Found");
  client.println("Content-Type: text/plain");
  client.println("Connection: close");
  client.println();
  if (isData) writeMetrics(client, ratio);
  client.stop();
}
#endif
}  // namespace

void setup() {
  Serial.begin(115200);
  for (int pin : kMuxPins) pinMode(pin, OUTPUT);
  pinMode(kAnalogPin, INPUT);
  analogReadResolution(12);
#ifdef ARCHSENSE_AP_PASSWORD
  static_assert(sizeof(ARCHSENSE_AP_PASSWORD) >= 9 &&
                sizeof(ARCHSENSE_AP_PASSWORD) <= 64,
                "Use an AP password of 8–63 characters");
  wifiReady = WiFi.softAP("ArchSense", ARCHSENSE_AP_PASSWORD);
  if (wifiReady) {
    server.begin();
    Serial.println(WiFi.softAPIP());
  }
#endif
}

void loop() {
  const unsigned long start = millis();
  float forces[kSensorCount];
  float total = 0;
  for (int index = 0; index < kSensorCount; ++index) {
    selectChannel(kFirstChannel + index);
    analogRead(kAnalogPin);  // Discard the first conversion after switching.
    forces[index] = calibrate(analogRead(kAnalogPin));
    total += forces[index];
  }

  const float midfoot = forces[kMidfoot[0]] + forces[kMidfoot[1]];
  const float ratio = total > 0 ? midfoot / total : 0;
  if (total > 0) {
    sumMidfoot += midfoot;
    sumTotal += total;
    sumRatio += ratio;
    if (ratio > peakRatio) peakRatio = ratio;
    ++loadedSamples;
  }

  Serial.print("Forces:");
  for (float force : forces) {
    Serial.print(' ');
    Serial.print(force);
  }
  Serial.print(" | Total:");
  Serial.print(total);
  Serial.print(" Mid:");
  Serial.print(midfoot);
  Serial.print(" | ");
  writeMetrics(Serial, ratio);

#ifdef ARCHSENSE_AP_PASSWORD
  if (wifiReady) serveMetrics(ratio);
#endif
  const unsigned long elapsed = millis() - start;
  if (elapsed < kSamplePeriodMs) delay(kSamplePeriodMs - elapsed);
}
