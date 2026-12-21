/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using BH.oM.Base;
using BH.oM.Spatial.ShapeProfiles;
using BH.oM.Structure.MaterialFragments;
using BH.oM.Structure.SectionProperties;
using EngineQuery = BH.Engine.Adapters.RFEM6.Query;

namespace BH.Adapter.RFEM6
{
    public static partial class Convert
    {
        /***************************************************/
        /**** Private Fields                            ****/
        /***************************************************/

        private const int MinimumSectionMatchScore = 85;
        private const int MinimumMaterialMatchScore = 80;

        private static readonly Regex CompactAlphanumeric = new Regex(
            @"[^a-zA-Z0-9]",
            RegexOptions.CultureInvariant);

        /***************************************************/
        /**** Private Methods                           ****/
        /***************************************************/

        private static string LibraryNameKey(string name)
        {
            if (string.IsNullOrWhiteSpace(name))
                return string.Empty;

            return CompactAlphanumeric.Replace(name, string.Empty).ToUpperInvariant();
        }

        private static IBHoMObject MatchLibraryObject(
            string rfemName,
            IEnumerable<IBHoMObject> library,
            Func<string, string> lookupKeyFactory,
            int minimumScore,
            out int bestScore)
        {
            bestScore = 0;
            if (string.IsNullOrWhiteSpace(rfemName) || library == null)
                return null;

            string lookupKey = lookupKeyFactory(rfemName);
            if (string.IsNullOrEmpty(lookupKey))
                return null;

            Dictionary<int, HashSet<IBHoMObject>> matchScores = new Dictionary<int, HashSet<IBHoMObject>>();
            foreach (IBHoMObject libraryObject in library)
            {
                if (libraryObject == null || string.IsNullOrWhiteSpace(libraryObject.Name))
                    continue;

                string libraryKey = LibraryNameKey(libraryObject.Name);
                int score = BH.Engine.Search.Compute.MatchScore(lookupKey, libraryKey);
                if (matchScores.TryGetValue(score, out HashSet<IBHoMObject> objectsAtScore))
                    objectsAtScore.Add(libraryObject);
                else
                    matchScores[score] = new HashSet<IBHoMObject>() { libraryObject };
            }

            if (matchScores.Count == 0)
                return null;

            KeyValuePair<int, HashSet<IBHoMObject>> bestBucket = matchScores.OrderByDescending(pair => pair.Key).First();
            bestScore = bestBucket.Key;
            if (bestScore < minimumScore)
                return null;

            IBHoMObject result = bestBucket.Value.First();
            if (bestBucket.Value.Count <= 1)
                return result;

            foreach (IBHoMObject candidate in bestBucket.Value)
            {
                string candidateKey = LibraryNameKey(candidate.Name);
                if (IsAnagramUsingSort(candidateKey, lookupKey))
                {
                    result = candidate;
                    break;
                }
            }

            return result;
        }

        private static IMaterialFragment MatchMaterialLibraryObject(
            string rfemMaterialName,
            List<IMaterialFragment> matLibrary,
            out int bestScore)
        {
            bestScore = 0;
            if (string.IsNullOrWhiteSpace(rfemMaterialName) || matLibrary == null || matLibrary.Count == 0)
                return null;

            string usaConcreteName = EngineQuery.UsaConcreteLibraryName(rfemMaterialName);
            if (!string.IsNullOrEmpty(usaConcreteName))
            {
                IMaterialFragment usaConcrete = matLibrary.FirstOrDefault(material => material is Concrete
                    && usaConcreteName.Equals(material.Name, StringComparison.OrdinalIgnoreCase));

                if (usaConcrete != null)
                {
                    bestScore = 100;
                    return usaConcrete;
                }
            }

            IMaterialFragment europeanSteel = EngineQuery.MatchEuropeanSteelMaterial(rfemMaterialName, matLibrary.Cast<IBHoMObject>()) as IMaterialFragment;
            if (europeanSteel != null)
            {
                bestScore = 100;
                return europeanSteel;
            }

            string gradeToken = EngineQuery.EuropeanSteelGradeToken(rfemMaterialName);
            if (!string.IsNullOrEmpty(gradeToken))
            {
                List<IMaterialFragment> gradeCandidates = matLibrary
                    .Where(material => material != null
                        && LibraryNameKey(material.Name).IndexOf(gradeToken, StringComparison.Ordinal) >= 0)
                    .ToList();

                if (gradeCandidates.Count > 0)
                {
                    IMaterialFragment gradeMatch = MatchMaterialFromCandidates(
                        rfemMaterialName,
                        gradeCandidates,
                        out bestScore);

                    if (gradeMatch != null)
                        return gradeMatch;
                }
            }

            return MatchMaterialFromCandidates(rfemMaterialName, matLibrary, out bestScore);
        }

        private static IMaterialFragment MatchMaterialFromCandidates(
            string rfemMaterialName,
            List<IMaterialFragment> candidates,
            out int bestScore)
        {
            IEnumerable<IBHoMObject> libraryObjects = candidates.Cast<IBHoMObject>();
            IBHoMObject match = MatchLibraryObject(
                rfemMaterialName,
                libraryObjects,
                EngineQuery.RfemMaterialLibraryLookupKey,
                MinimumMaterialMatchScore,
                out bestScore);

            return match as IMaterialFragment;
        }

        // Section integration can throw for degenerate profiles. Returning null lets the caller fall back to the library match or an ExplicitSection.
        private static ISectionProperty SectionFromProfile(IProfile profile, IMaterialFragment sectionMaterial, string displayName)
        {
            try
            {
                return BH.Engine.Structure.Create.GenericSectionFromProfile(profile, sectionMaterial, displayName);
            }
            catch (Exception ex)
            {
                BH.Engine.Base.Compute.RecordWarning($"The section properties of the RFEM6 section {displayName} could not be computed from its {profile.GetType().Name} ({ex.GetType().Name}: {ex.Message}). It will be read from the BHoM library or as ExplicitSection instead.");
                return null;
            }
        }

        /***************************************************/
        /**** Public Methods                            ****/
        /***************************************************/

        public static ISectionProperty TryCreateSectionFromParametricRfemName(
            string rfemSectionName,
            IMaterialFragment sectionMaterial)
        {
            if (string.IsNullOrWhiteSpace(rfemSectionName) || sectionMaterial == null)
                return null;

            string displayName = rfemSectionName.Split('|')[0].Trim();

            if (EngineQuery.TryParseRfemISectionName(
                    rfemSectionName,
                    out double height,
                    out double width,
                    out double webThickness,
                    out double flangeThickness,
                    out double rootRadius,
                    out double toeRadius))
            {
                ISectionProfile profile = BH.Engine.Spatial.Create.ISectionProfile(
                    height,
                    width,
                    webThickness,
                    flangeThickness,
                    rootRadius,
                    toeRadius);

                if (profile == null)
                    return null;

                return SectionFromProfile(profile, sectionMaterial, displayName);
            }

            if (EngineQuery.TryParseRfemRhsSectionName(
                    rfemSectionName,
                    out height,
                    out width,
                    out double thickness,
                    out double outerRadius,
                    out double innerRadius))
            {
                BoxProfile profile = BH.Engine.Spatial.Create.BoxProfile(
                    height,
                    width,
                    thickness,
                    outerRadius,
                    innerRadius);

                if (profile == null)
                    return null;

                return SectionFromProfile(profile, sectionMaterial, displayName);
            }

            if (EngineQuery.TryParseRfemFlatSectionName(rfemSectionName, out double flatWidth, out double flatThickness))
            {
                // RFEM FLAT is breadth/thickness. BHoM RectangleProfile is (height, width), and the flat's thin direction is its height.
                IProfile flatProfile = BH.Engine.Spatial.Create.RectangleProfile(flatThickness, flatWidth);
                if (flatProfile == null)
                    return null;

                return SectionFromProfile(flatProfile, sectionMaterial, displayName);
            }

            if (!EngineQuery.TryParseParametricRfemSectionName(
                    rfemSectionName,
                    out double rectWidth,
                    out double rectHeight,
                    out double diameter))
                return null;

            // RFEM R_M1 is breadth/height (b/h). BHoM RectangleProfile is (height, width).
            IProfile parametricProfile = diameter > 0
                ? (IProfile)BH.Engine.Spatial.Create.CircleProfile(diameter)
                : BH.Engine.Spatial.Create.RectangleProfile(rectHeight, rectWidth);

            if (parametricProfile == null)
                return null;

            return SectionFromProfile(parametricProfile, sectionMaterial, displayName);
        }

        /***************************************************/
    }
}

