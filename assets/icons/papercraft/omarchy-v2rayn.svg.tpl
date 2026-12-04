<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 256 256">
  <title>v2rayN</title>
  <desc>The v2rayN launcher mark in Omarchy's Papercraft style.</desc>
  <!-- Adapted from 2dust/v2rayN's Linux icon in 7.24.9. See assets/COPYING.v2rayN. -->
  <defs>
    <linearGradient id="badge" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="{{ icon_main }}"/>
      <stop offset="1" stop-color="{{ icon_main_end }}"/>
    </linearGradient>
  </defs>
  <circle cx="128" cy="132" r="112" fill="{{ icon_shadow }}"/>
  <circle cx="128" cy="124" r="112" fill="url(#badge)"/>
  <g fill="{{ icon_contrast }}">
    <circle cx="128" cy="124" r="95" opacity=".32"/>
    <circle cx="128" cy="124" r="80" opacity=".35"/>
    <circle cx="128" cy="124" r="66" opacity=".55"/>
  </g>
  <path d="M58 69H102V126L159 69H209L73 205V87H58Z" fill="{{ icon_shadow }}" transform="translate(0 7)"/>
  <path d="M58 69H102V126L159 69H209L73 205V87H58Z" fill="{{ icon_paper }}"/>
</svg>
