#!/usr/bin/env sh
set -e
APP_HOME=$(dirname "$(readlink -f "$0")")
WRAPPER_JAR="$APP_HOME/gradle/wrapper/gradle-wrapper.jar"
PROPS="$APP_HOME/gradle/wrapper/gradle-wrapper.properties"
if [ ! -f "$WRAPPER_JAR" ]; then
  DIST_URL=$(grep distributionUrl "$PROPS" | sed 's/.*=//' | sed 's#\\:##g' | sed 's#https\\#https#g' | sed 's#\\/#/#g')
  # fallback known good
  [ -n "$DIST_URL" ] || DIST_URL="https://services.gradle.org/distributions/gradle-8.7-bin.zip"
  TMP=$(mktemp -d)
  echo "Downloading Gradle wrapper..."
  curl -fsSL -o "$TMP/g.zip" "$DIST_URL"
  unzip -q "$TMP/g.zip" -d "$TMP"
  JAR=$(find "$TMP" -name 'gradle-wrapper-*.jar' | head -n1)
  mkdir -p "$(dirname "$WRAPPER_JAR")"
  cp "$JAR" "$WRAPPER_JAR"
  rm -rf "$TMP"
fi
exec java -Dorg.gradle.appname=gradlew -classpath "$WRAPPER_JAR" org.gradle.wrapper.GradleWrapperMain "$@"
