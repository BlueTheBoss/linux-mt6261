/* SPDX-License-Identifier: GPL-2.0-only */
#include "lavsdk_manifest.h"

#include <stdio.h>
#include <string.h>

static const char valid_manifest[] =
	"format=lavos-app-v1\n"
	"app_id=lavos.notes\n"
	"name=Notes\n"
	"version=1.0.0\n"
	"entry=bin/notes.bflt\n"
	"license=MIT\n"
	"capabilities=storage, settings\n"
	"memory_limit_kib=96\n";

static int rejected(const char *text, const char *expected)
{
	lav_manifest_t manifest;
	char error[96];
	int rc = lavsdk_manifest_parse_kv(text, strlen(text), &manifest,
					 error, sizeof(error));

	return rc != 0 && (!expected || strstr(error, expected) != NULL);
}

int main(void)
{
	lav_manifest_t manifest;
	char error[96];
	char long_manifest[512];
	static const char embedded_nul[] = {
		"format=lavos-app-v1\napp_id=lavos.a\0hidden\n"
		"name=A\nversion=1\nentry=bin/a\nlicense=MIT\n"
	};
	int rc;

	rc = lavsdk_manifest_parse_kv(valid_manifest, strlen(valid_manifest),
				      &manifest, error, sizeof(error));
	if (rc || manifest.memory_limit_kib != 96 ||
	    manifest.capabilities != (LAV_CAP_STORAGE | LAV_CAP_SETTINGS) ||
	    manifest.app_type != LAV_APP_TYPE_BUILTIN)
		return 1;

	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\napp_id=lavos.b\n"
		      "name=A\nversion=1\nentry=bin/a\nlicense=MIT\n", "duplicate"))
		return 2;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\nname=A\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\nunknown=x\n", "unknown"))
		return 3;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\nname=A\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\nmemory_limit_kib=-1\n", "invalid"))
		return 4;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\nname=A\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\nstorage_limit_kib=4294967296\n", "invalid"))
		return 5;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\nname=A\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\ncapabilities=evilstorage\n", "invalid"))
		return 6;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\nname=A\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\napp_type=unknown\n", "invalid"))
		return 7;
	if (!rejected("format=lavos-app-v1\napp_id=lavos..notes\nname=A\n"
		      "version=1\nentry=bin/a\nlicense=MIT\n", "invalid"))
		return 8;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.foo_bar\nname=A\n"
		      "version=1\nentry=bin/a\nlicense=MIT\n", "invalid"))
		return 9;
	strcpy(long_manifest, "format=");
	memset(long_manifest + strlen(long_manifest), 'x', 200);
	long_manifest[strlen("format=") + 200] = '\0';
	if (!rejected(long_manifest, "line exceeds"))
		return 10;
	if (!rejected("format=lavos-app-v1\napp_id=lavos.a\n"
		      "name=This application name is too long\nversion=1\n"
		      "entry=bin/a\nlicense=MIT\n", "invalid"))
		return 11;
	rc = lavsdk_manifest_parse_kv(embedded_nul, sizeof(embedded_nul),
				      &manifest, error, sizeof(error));
	if (!rc || !strstr(error, "NUL"))
		return 12;
	rc = lavsdk_manifest_parse_kv(valid_manifest, strlen(valid_manifest),
				      &manifest, error, sizeof(error));
	if (rc)
		return 13;
	manifest.app_type = (lav_app_type_t)99;
	if (!lavsdk_manifest_validate(&manifest, error, sizeof(error)) ||
	    !strstr(error, "application type"))
		return 14;

	puts("lavsdk manifest cases passed");
	return 0;
}
