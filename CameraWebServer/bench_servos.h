#pragma once
#include <Arduino.h>
#include <driver/ledc.h>

// Project wiring: D3 is the original pan output. D1 is the bench tilt output.
constexpr int PanPin = D3;
constexpr int TiltPin = D1;
constexpr int PanDirection = 1;
constexpr int TiltDirection = 1;

class BenchServos {
 public:
  bool write(int pan, int tilt) {
    if (!attached) {
      ledc_timer_config_t timer = {};
      timer.speed_mode = LEDC_LOW_SPEED_MODE;
      timer.duty_resolution = LEDC_TIMER_14_BIT;
      timer.timer_num = LEDC_TIMER_2;
      timer.freq_hz = 50;
      timer.clk_cfg = LEDC_AUTO_CLK;
      if (ledc_timer_config(&timer) != ESP_OK) return false;
      if (!attach(PanPin, LEDC_CHANNEL_6, pan)) return false;
      if (!attach(TiltPin, LEDC_CHANNEL_7, tilt)) {
        ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_6, 0);
        return false;
      }
      attached = true;
      return true;
    }
    if (apply(LEDC_CHANNEL_6, pan) && apply(LEDC_CHANNEL_7, tilt)) return true;
    ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_6, 0);
    ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_7, 0);
    return false;
  }

 private:
  bool attached = false;
  static uint32_t duty(int angle) {
    // 90 degrees is a 1500 us neutral pulse in a 20 ms period.
    const int pulseUs = 1000 + (angle * 1000 + 90) / 180;
    return (pulseUs * 16384u + 10000u) / 20000u;
  }
  static bool attach(int pin, ledc_channel_t channel, int angle) {
    ledc_channel_config_t config = {};
    config.gpio_num = pin;
    config.speed_mode = LEDC_LOW_SPEED_MODE;
    config.channel = channel;
    config.timer_sel = LEDC_TIMER_2;
    config.duty = duty(angle);
    return ledc_channel_config(&config) == ESP_OK;
  }
  static bool apply(ledc_channel_t channel, int angle) {
    return ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty(angle)) == ESP_OK &&
           ledc_update_duty(LEDC_LOW_SPEED_MODE, channel) == ESP_OK;
  }
};
